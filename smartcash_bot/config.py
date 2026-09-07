"""Configuration loading for the SmartCash trading bot."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


@dataclass
class RiskConfig:
    max_position_pct: float = 0.10      # max fraction of equity in one position
    max_positions: int = 8              # max simultaneous open positions
    stop_loss_pct: float = 0.05         # exit if price falls 5% below entry
    take_profit_pct: float = 0.15       # exit if price rises 15% above entry
    max_daily_loss_pct: float = 0.03    # halt trading for the day past this drawdown
    allow_fractional: bool = False      # size positions in fractional shares
    min_order_value: float = 1.0        # skip orders smaller than this (account currency)


@dataclass
class DcaConfig:
    enabled: bool = False
    amount: float = 0.0                 # deposit amount in `currency`
    currency: str = "USD"               # converted to USD at deposit time
    weekday: int = 0                    # 0 = Monday


@dataclass
class StrategyConfig:
    name: str = "sma_crossover"
    params: dict = field(default_factory=dict)


@dataclass
class BotConfig:
    symbols: list[str] = field(default_factory=lambda: ["AAPL", "MSFT", "GOOGL"])
    interval: str = "1d"                # bar interval: 1d, 1h, 15m ...
    lookback_days: int = 365            # history window fetched for indicators
    starting_cash: float = 100_000.0
    poll_seconds: int = 300             # live-loop sleep between cycles
    broker: str = "paper"               # "paper" or "alpaca"
    state_file: str = "portfolio_state.json"
    # Listing currency per symbol for anything not quoted in USD,
    # e.g. {"WISE.L": "GBp", "000660.KS": "KRW"}. Prices are converted
    # to USD so the whole portfolio is tracked in one currency.
    currencies: dict = field(default_factory=dict)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    dca: DcaConfig = field(default_factory=DcaConfig)
    # Alpaca credentials are only read from the environment, never from the
    # YAML file, so keys don't end up committed to the repo.
    alpaca_key_id: str | None = None
    alpaca_secret: str | None = None
    alpaca_base_url: str = "https://paper-api.alpaca.markets"


def load_config(path: str | os.PathLike | None = None) -> BotConfig:
    """Load config from YAML (if present) and environment variables."""
    cfg = BotConfig()
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if cfg_path.exists():
        raw = yaml.safe_load(cfg_path.read_text()) or {}
        for key in ("symbols", "interval", "lookback_days", "starting_cash",
                    "poll_seconds", "broker", "state_file", "currencies"):
            if key in raw:
                setattr(cfg, key, raw[key])
        if "strategy" in raw:
            s = raw["strategy"]
            cfg.strategy = StrategyConfig(
                name=s.get("name", cfg.strategy.name),
                params=s.get("params", {}) or {},
            )
        if "risk" in raw:
            r = raw["risk"]
            cfg.risk = RiskConfig(**{
                k: r[k] for k in RiskConfig.__dataclass_fields__ if k in r
            })
        if "dca" in raw:
            d = raw["dca"]
            cfg.dca = DcaConfig(**{
                k: d[k] for k in DcaConfig.__dataclass_fields__ if k in d
            })
    cfg.alpaca_key_id = os.environ.get("ALPACA_KEY_ID")
    cfg.alpaca_secret = os.environ.get("ALPACA_SECRET_KEY")
    cfg.alpaca_base_url = os.environ.get("ALPACA_BASE_URL", cfg.alpaca_base_url)
    return cfg

"""Integration test for the TradingBot cycle with mocked market data."""

import numpy as np
import pandas as pd
import pytest

from smartcash_bot.bot import TradingBot
from smartcash_bot.config import BotConfig, StrategyConfig

from conftest import make_ohlcv


def uptrend_ending_in_cross():
    """Series whose final bar completes a fast-over-slow golden cross."""
    from smartcash_bot.strategy import make_strategy

    down = np.linspace(120, 100, 60)
    up = np.linspace(100, 118, 30)
    df = make_ohlcv(np.concatenate([down, up]))
    sig = make_strategy("sma_crossover", {"fast": 5, "slow": 20}).signals(df)
    cross_pos = sig.index.get_loc(sig[sig == 1].index[-1])
    return df.iloc[: cross_pos + 1]


@pytest.fixture
def bot(tmp_path, monkeypatch):
    cfg = BotConfig(
        symbols=["FAKE"],
        starting_cash=50_000,
        state_file=str(tmp_path / "state.json"),
        strategy=StrategyConfig(name="sma_crossover",
                                params={"fast": 5, "slow": 20}),
    )
    bot = TradingBot(cfg)
    monkeypatch.setattr(
        "smartcash_bot.bot.data.fetch_history",
        lambda symbol, lookback_days, interval: uptrend_ending_in_cross(),
    )
    return bot


def test_cycle_buys_on_golden_cross(bot):
    df = uptrend_ending_in_cross()
    assert bot.strategy.latest_signal(df) == 1  # sanity: fixture crosses now

    bot.run_cycle()
    assert "FAKE" in bot.portfolio.positions
    pos = bot.portfolio.positions["FAKE"]
    assert pos.qty > 0
    # sized at ~10% of equity
    assert pos.cost_basis <= 50_000 * 0.10 + pos.avg_price


def test_cycle_is_idempotent_on_same_signal(bot):
    bot.run_cycle()
    trades_after_first = len(bot.portfolio.trades)
    bot.run_cycle()  # same signal again — already long, must not re-buy
    assert len(bot.portfolio.trades) == trades_after_first


def test_stop_loss_exit_on_next_cycle(bot, monkeypatch):
    bot.run_cycle()
    assert "FAKE" in bot.portfolio.positions
    entry = bot.portfolio.positions["FAKE"].avg_price

    crashed = uptrend_ending_in_cross()
    for col in ("Open", "High", "Low", "Close"):
        crashed[col] = crashed[col] * (1 - 0.10)  # gap 10% below entry
    monkeypatch.setattr(
        "smartcash_bot.bot.data.fetch_history",
        lambda symbol, lookback_days, interval: crashed,
    )
    bot.run_cycle()
    stops = [t for t in bot.portfolio.trades
             if t.side == "sell" and t.reason == "stop_loss"]
    assert len(stops) == 1
    assert stops[0].price < entry
    # The crashed series still ends in a BUY signal, so the bot may re-enter
    # at the lower price after stopping out — any current position must be new.
    pos = bot.portfolio.positions.get("FAKE")
    if pos is not None:
        assert pos.avg_price < entry

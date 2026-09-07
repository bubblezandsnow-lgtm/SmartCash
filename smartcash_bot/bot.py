"""TradingBot: the live orchestration loop tying data → strategy → risk → broker."""

from __future__ import annotations

import logging
import time
from datetime import date

from . import data
from .broker import make_broker
from .config import BotConfig
from .portfolio import Portfolio
from .risk import RiskManager
from .strategy import BUY, SELL, make_strategy

log = logging.getLogger(__name__)


class TradingBot:
    def __init__(self, config: BotConfig):
        self.cfg = config
        self.portfolio = Portfolio(config.starting_cash, config.state_file)
        self.broker = make_broker(config.broker, self.portfolio, config)
        self.strategy = make_strategy(config.strategy.name, config.strategy.params)
        self.risk = RiskManager(config.risk)
        self._day: date | None = None
        self._day_start_equity: float = 0.0
        self._halted_today = False

    # ---- one full evaluation cycle ----------------------------------------

    def run_cycle(self) -> None:
        prices: dict[str, float] = {}
        frames = {}
        for symbol in self.cfg.symbols:
            try:
                df = data.fetch_history(symbol, self.cfg.lookback_days,
                                        self.cfg.interval)
                currency = self.cfg.currencies.get(symbol, "USD")
                if currency != "USD":
                    df = data.to_usd(df, currency, self.cfg.lookback_days)
            except Exception as exc:
                log.warning("Skipping %s: %s", symbol, exc)
                continue
            if len(df) < self.strategy.min_bars():
                log.warning("Skipping %s: only %d bars, need %d",
                            symbol, len(df), self.strategy.min_bars())
                continue
            frames[symbol] = df
            prices[symbol] = float(df["Close"].iloc[-1])

        if not prices:
            log.error("No data for any configured symbol; nothing to do")
            return

        self._roll_day(prices)
        self._maybe_dca()
        equity = self.portfolio.equity(prices)
        log.info("Equity: $%.2f | cash $%.2f | %d position(s)",
                 equity, self.portfolio.cash, len(self.portfolio.positions))

        # 1. Protective exits always run, even when trading is halted.
        for symbol, reason in self.risk.check_exits(self.portfolio, prices):
            pos = self.portfolio.positions[symbol]
            self.broker.sell(symbol, pos.qty, prices[symbol], reason)

        # 2. Daily circuit breaker.
        if self._halted_today or self.risk.daily_loss_exceeded(
                self._day_start_equity, self.portfolio.equity(prices)):
            if not self._halted_today:
                log.warning("Daily loss limit hit — halting new entries until tomorrow")
                self._halted_today = True
            return

        # 3. Strategy signals.
        for symbol, df in frames.items():
            sig = self.strategy.latest_signal(df)
            price = prices[symbol]
            if sig == BUY and symbol not in self.portfolio.positions:
                qty = self.risk.position_size(self.portfolio, price, prices)
                if qty > 0:
                    self.broker.buy(symbol, qty, price)
                else:
                    log.info("BUY signal on %s but sizing/limits gave qty=0", symbol)
            elif sig == SELL and symbol in self.portfolio.positions:
                pos = self.portfolio.positions[symbol]
                self.broker.sell(symbol, pos.qty, price)

    def _maybe_dca(self) -> None:
        """Deposit the weekly DCA amount once on the configured weekday."""
        dca = self.cfg.dca
        if not dca.enabled:
            return
        today = date.today()
        if today.weekday() != dca.weekday:
            return
        if self.portfolio.meta.get("last_dca_date") == today.isoformat():
            return
        amount_usd = dca.amount
        if dca.currency.upper() != "USD":
            try:
                rate = data.fx_rate(f"{dca.currency.upper()}USD=X")
            except Exception as exc:
                log.warning("DCA skipped: could not get %s/USD rate (%s)",
                            dca.currency, exc)
                return
            amount_usd = dca.amount * rate
        self.portfolio.meta["last_dca_date"] = today.isoformat()
        self.portfolio.deposit(
            amount_usd, note=f"weekly DCA {dca.amount:g} {dca.currency}")
        log.info("DCA deposit: $%.2f (%g %s)", amount_usd, dca.amount,
                 dca.currency)

    def _roll_day(self, prices: dict[str, float]) -> None:
        today = date.today()
        if self._day != today:
            self._day = today
            self._day_start_equity = self.portfolio.equity(prices)
            self._halted_today = False

    # ---- continuous loop ---------------------------------------------------

    def run_forever(self) -> None:
        log.info("Starting bot: strategy=%s broker=%s symbols=%s (poll %ss)",
                 self.strategy.name, self.cfg.broker,
                 ",".join(self.cfg.symbols), self.cfg.poll_seconds)
        while True:
            try:
                self.run_cycle()
            except KeyboardInterrupt:
                log.info("Stopped by user")
                break
            except Exception:
                log.exception("Cycle failed; retrying after sleep")
            time.sleep(self.cfg.poll_seconds)

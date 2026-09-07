"""Risk management: position sizing and protective exits."""

from __future__ import annotations

import math

from .config import RiskConfig
from .portfolio import Portfolio


class RiskManager:
    def __init__(self, config: RiskConfig):
        self.cfg = config

    def position_size(self, portfolio: Portfolio, price: float,
                      prices: dict[str, float]) -> int:
        """Whole-share quantity for a new position, or 0 if not allowed."""
        if price <= 0:
            return 0
        if len(portfolio.positions) >= self.cfg.max_positions:
            return 0
        equity = portfolio.equity(prices)
        budget = min(equity * self.cfg.max_position_pct, portfolio.cash)
        qty = math.floor(budget / price)
        return max(qty, 0)

    def check_exits(self, portfolio: Portfolio,
                    prices: dict[str, float]) -> list[tuple[str, str]]:
        """Return [(symbol, reason)] for positions that hit stop/take levels."""
        exits = []
        for sym, pos in portfolio.positions.items():
            price = prices.get(sym)
            if price is None:
                continue
            change = (price - pos.avg_price) / pos.avg_price
            if change <= -self.cfg.stop_loss_pct:
                exits.append((sym, "stop_loss"))
            elif change >= self.cfg.take_profit_pct:
                exits.append((sym, "take_profit"))
        return exits

    def daily_loss_exceeded(self, day_start_equity: float,
                            current_equity: float) -> bool:
        if day_start_equity <= 0:
            return False
        drawdown = (day_start_equity - current_equity) / day_start_equity
        return drawdown >= self.cfg.max_daily_loss_pct

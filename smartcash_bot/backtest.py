"""Backtester: replay a strategy over history and report performance."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import RiskConfig
from .portfolio import Portfolio
from .risk import RiskManager
from .strategy import BUY, SELL, Strategy

TRADING_DAYS_PER_YEAR = 252


@dataclass
class BacktestResult:
    symbol: str
    strategy: str
    start: str
    end: str
    starting_cash: float
    ending_equity: float
    total_return_pct: float
    buy_hold_return_pct: float
    max_drawdown_pct: float
    sharpe: float
    num_trades: int
    win_rate_pct: float
    equity_curve: pd.Series = field(repr=False, default=None)

    def summary(self) -> str:
        return (
            f"Backtest {self.symbol} | {self.strategy} | {self.start} → {self.end}\n"
            f"  Ending equity:   ${self.ending_equity:,.2f} "
            f"(started ${self.starting_cash:,.2f})\n"
            f"  Total return:    {self.total_return_pct:+.2f}%\n"
            f"  Buy & hold:      {self.buy_hold_return_pct:+.2f}%\n"
            f"  Max drawdown:    {self.max_drawdown_pct:.2f}%\n"
            f"  Sharpe (annual): {self.sharpe:.2f}\n"
            f"  Trades:          {self.num_trades} "
            f"(win rate {self.win_rate_pct:.1f}%)"
        )


def run_backtest(df: pd.DataFrame, strategy: Strategy,
                 starting_cash: float = 100_000.0,
                 risk: RiskConfig | None = None,
                 symbol: str = "TEST") -> BacktestResult:
    """Replay strategy signals bar-by-bar with the same risk rules as live.

    Signals computed on bar t execute at the next bar's open to avoid
    look-ahead bias.
    """
    risk = risk or RiskConfig()
    rm = RiskManager(risk)
    portfolio = Portfolio(starting_cash=starting_cash)
    signals = strategy.signals(df)

    closes = df["Close"]
    opens = df["Open"]
    equity_points = []
    wins = losses = 0

    for i in range(len(df) - 1):
        exec_price = float(opens.iloc[i + 1])
        prices = {symbol: float(closes.iloc[i])}

        # Protective exits check against the current close.
        for sym, reason in rm.check_exits(portfolio, prices):
            pos = portfolio.positions[sym]
            pnl = exec_price - pos.avg_price
            portfolio.sell(sym, pos.qty, exec_price, reason)
            wins, losses = (wins + 1, losses) if pnl > 0 else (wins, losses + 1)

        sig = signals.iloc[i]
        if sig == BUY and symbol not in portfolio.positions:
            qty = rm.position_size(portfolio, exec_price, prices)
            if qty > 0:
                portfolio.buy(symbol, qty, exec_price)
        elif sig == SELL and symbol in portfolio.positions:
            pos = portfolio.positions[symbol]
            pnl = exec_price - pos.avg_price
            portfolio.sell(symbol, pos.qty, exec_price)
            wins, losses = (wins + 1, losses) if pnl > 0 else (wins, losses + 1)

        equity_points.append(portfolio.equity({symbol: float(closes.iloc[i + 1])}))

    equity = pd.Series(equity_points, index=df.index[1:], dtype=float)
    if equity.empty:
        equity = pd.Series([starting_cash], index=df.index[:1], dtype=float)

    returns = equity.pct_change().dropna()
    sharpe = 0.0
    if len(returns) > 1 and returns.std() > 0:
        sharpe = float(returns.mean() / returns.std() * np.sqrt(TRADING_DAYS_PER_YEAR))

    running_max = equity.cummax()
    max_dd = float(((equity - running_max) / running_max).min() * -100)

    ending = float(equity.iloc[-1])
    closed_trades = wins + losses
    return BacktestResult(
        symbol=symbol,
        strategy=strategy.name,
        start=str(df.index[0].date()) if hasattr(df.index[0], "date") else str(df.index[0]),
        end=str(df.index[-1].date()) if hasattr(df.index[-1], "date") else str(df.index[-1]),
        starting_cash=starting_cash,
        ending_equity=ending,
        total_return_pct=(ending / starting_cash - 1) * 100,
        buy_hold_return_pct=float(closes.iloc[-1] / closes.iloc[0] - 1) * 100,
        max_drawdown_pct=max_dd,
        sharpe=sharpe,
        num_trades=len(portfolio.trades),
        win_rate_pct=(wins / closed_trades * 100) if closed_trades else 0.0,
        equity_curve=equity,
    )

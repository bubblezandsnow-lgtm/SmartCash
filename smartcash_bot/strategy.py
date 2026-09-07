"""Trading strategies.

Each strategy consumes an OHLCV DataFrame and emits a Signal for the most
recent bar (used live) or a full Series of signals (used by the backtester).
Signal values: 1 = buy/long, -1 = sell/exit, 0 = hold.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from . import indicators as ta

BUY, SELL, HOLD = 1, -1, 0


class Strategy(ABC):
    """Base class. Subclasses implement signals() over a full DataFrame."""

    name: str = "base"

    def __init__(self, **params):
        self.params = params

    @abstractmethod
    def signals(self, df: pd.DataFrame) -> pd.Series:
        """Vector of {1, -1, 0} aligned with df.index."""

    def latest_signal(self, df: pd.DataFrame) -> int:
        sig = self.signals(df)
        if sig.empty:
            return HOLD
        return int(sig.iloc[-1])

    def min_bars(self) -> int:
        """Minimum history length needed before signals are meaningful."""
        return 50


class SmaCrossover(Strategy):
    """Golden/death cross: buy when fast SMA crosses above slow, sell on cross below."""

    name = "sma_crossover"

    def __init__(self, fast: int = 20, slow: int = 50, **params):
        super().__init__(fast=fast, slow=slow, **params)
        self.fast, self.slow = fast, slow

    def signals(self, df: pd.DataFrame) -> pd.Series:
        close = df["Close"]
        fast = ta.sma(close, self.fast)
        slow = ta.sma(close, self.slow)
        above = (fast > slow).astype(int)
        cross = above.diff()
        sig = pd.Series(HOLD, index=df.index)
        sig[cross == 1] = BUY
        sig[cross == -1] = SELL
        return sig

    def min_bars(self) -> int:
        return self.slow + 5


class RsiMeanReversion(Strategy):
    """Buy oversold (RSI < low), sell overbought (RSI > high)."""

    name = "rsi_reversion"

    def __init__(self, window: int = 14, low: float = 30.0, high: float = 70.0,
                 **params):
        super().__init__(window=window, low=low, high=high, **params)
        self.window, self.low, self.high = window, low, high

    def signals(self, df: pd.DataFrame) -> pd.Series:
        rsi = ta.rsi(df["Close"], self.window)
        sig = pd.Series(HOLD, index=df.index)
        # Trigger on the crossing back through the threshold, not while pinned
        # beyond it, to avoid firing every bar of an extended move.
        crossed_up = (rsi > self.low) & (rsi.shift() <= self.low)
        crossed_down = (rsi < self.high) & (rsi.shift() >= self.high)
        sig[crossed_up] = BUY
        sig[crossed_down] = SELL
        return sig

    def min_bars(self) -> int:
        return self.window * 3


class MacdMomentum(Strategy):
    """Buy when MACD line crosses above its signal line, sell on cross below."""

    name = "macd_momentum"

    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9, **params):
        super().__init__(fast=fast, slow=slow, signal=signal, **params)
        self.fast, self.slow, self.signal = fast, slow, signal

    def signals(self, df: pd.DataFrame) -> pd.Series:
        macd_line, signal_line, _ = ta.macd(df["Close"], self.fast, self.slow,
                                            self.signal)
        above = (macd_line > signal_line).astype(int)
        cross = above.diff()
        sig = pd.Series(HOLD, index=df.index)
        sig[cross == 1] = BUY
        sig[cross == -1] = SELL
        return sig

    def min_bars(self) -> int:
        return self.slow + self.signal + 5


class BollingerBreakout(Strategy):
    """Mean-reversion on Bollinger bands: buy at lower-band touch, sell at upper."""

    name = "bollinger"

    def __init__(self, window: int = 20, num_std: float = 2.0, **params):
        super().__init__(window=window, num_std=num_std, **params)
        self.window, self.num_std = window, num_std

    def signals(self, df: pd.DataFrame) -> pd.Series:
        close = df["Close"]
        _, upper, lower = ta.bollinger(close, self.window, self.num_std)
        sig = pd.Series(HOLD, index=df.index)
        sig[(close < lower) & (close.shift() >= lower.shift())] = BUY
        sig[(close > upper) & (close.shift() <= upper.shift())] = SELL
        return sig

    def min_bars(self) -> int:
        return self.window + 5


STRATEGIES: dict[str, type[Strategy]] = {
    cls.name: cls
    for cls in (SmaCrossover, RsiMeanReversion, MacdMomentum, BollingerBreakout)
}


def make_strategy(name: str, params: dict | None = None) -> Strategy:
    try:
        cls = STRATEGIES[name]
    except KeyError:
        raise ValueError(
            f"Unknown strategy {name!r}. Available: {', '.join(sorted(STRATEGIES))}"
        ) from None
    return cls(**(params or {}))

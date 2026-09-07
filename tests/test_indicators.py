import numpy as np
import pandas as pd

from smartcash_bot import indicators as ta


def test_sma_matches_manual():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    out = ta.sma(s, 3)
    assert np.isnan(out.iloc[1])
    assert out.iloc[2] == 2.0
    assert out.iloc[4] == 4.0


def test_rsi_bounds_and_direction():
    up = pd.Series(np.linspace(100, 200, 60))
    down = pd.Series(np.linspace(200, 100, 60))
    rsi_up = ta.rsi(up).dropna()
    rsi_down = ta.rsi(down).dropna()
    assert ((rsi_up >= 0) & (rsi_up <= 100)).all()
    assert rsi_up.iloc[-1] > 70          # steady climb → overbought
    assert rsi_down.iloc[-1] < 30        # steady fall → oversold


def test_macd_positive_in_uptrend():
    s = pd.Series(np.linspace(100, 300, 120))
    macd_line, signal_line, hist = ta.macd(s)
    assert macd_line.iloc[-1] > 0
    assert np.allclose(hist.dropna(), (macd_line - signal_line).dropna())


def test_bollinger_band_ordering():
    rng = np.random.default_rng(1)
    s = pd.Series(100 + rng.normal(0, 2, 100).cumsum())
    mid, upper, lower = ta.bollinger(s)
    valid = mid.notna()
    assert (upper[valid] >= mid[valid]).all()
    assert (lower[valid] <= mid[valid]).all()

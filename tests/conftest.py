import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_ohlcv(closes: np.ndarray) -> pd.DataFrame:
    """Build a synthetic OHLCV frame from a close-price series."""
    idx = pd.bdate_range("2023-01-02", periods=len(closes))
    closes = pd.Series(closes, index=idx, dtype=float)
    opens = closes.shift(1).fillna(closes.iloc[0])
    return pd.DataFrame({
        "Open": opens,
        "High": np.maximum(opens, closes) * 1.005,
        "Low": np.minimum(opens, closes) * 0.995,
        "Close": closes,
        "Volume": 1_000_000,
    }, index=idx)


@pytest.fixture
def trending_up():
    """~250 bars: flat then a strong uptrend, then a pullback."""
    rng = np.random.default_rng(42)
    flat = 100 + rng.normal(0, 0.3, 80).cumsum() * 0.1
    up = np.linspace(flat[-1], flat[-1] * 1.6, 120)
    down = np.linspace(up[-1], up[-1] * 0.85, 50)
    return make_ohlcv(np.concatenate([flat, up, down]))


@pytest.fixture
def choppy():
    """Mean-reverting series oscillating around 100."""
    rng = np.random.default_rng(7)
    t = np.arange(300)
    closes = 100 + 8 * np.sin(t / 12) + rng.normal(0, 0.5, 300)
    return make_ohlcv(closes)

import pytest

from smartcash_bot.strategy import (BUY, SELL, STRATEGIES, make_strategy)


def test_registry_and_factory():
    assert set(STRATEGIES) == {"sma_crossover", "rsi_reversion",
                               "macd_momentum", "bollinger"}
    s = make_strategy("sma_crossover", {"fast": 5, "slow": 10})
    assert s.fast == 5 and s.slow == 10
    with pytest.raises(ValueError):
        make_strategy("nope")


def test_sma_crossover_fires_on_trend(trending_up):
    s = make_strategy("sma_crossover", {"fast": 10, "slow": 30})
    sig = s.signals(trending_up)
    assert (sig == BUY).any(), "uptrend should trigger a golden cross"
    assert (sig == SELL).any(), "pullback should trigger a death cross"
    buy_idx = sig[sig == BUY].index[0]
    sell_after = sig[sig == SELL].index[sig[sig == SELL].index > buy_idx]
    assert len(sell_after) > 0


def test_rsi_reversion_fires_in_chop(choppy):
    s = make_strategy("rsi_reversion")
    sig = s.signals(choppy)
    assert (sig == BUY).any()
    assert (sig == SELL).any()


def test_macd_and_bollinger_produce_signals(trending_up, choppy):
    assert (make_strategy("macd_momentum").signals(trending_up) != 0).any()
    assert (make_strategy("bollinger").signals(choppy) != 0).any()


def test_latest_signal_is_int(trending_up):
    s = make_strategy("sma_crossover")
    assert s.latest_signal(trending_up) in (-1, 0, 1)

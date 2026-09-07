"""Tests for multi-currency conversion and the weekly DCA deposit."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from smartcash_bot import data
from smartcash_bot.bot import TradingBot
from smartcash_bot.config import BotConfig, DcaConfig, StrategyConfig

from conftest import make_ohlcv


def test_to_usd_converts_per_date(monkeypatch):
    df = make_ohlcv(np.full(10, 200.0))  # flat at 200 GBP
    rates = pd.Series(1.25, index=df.index.normalize())
    monkeypatch.setattr(data, "fetch_fx", lambda pair, lookback_days=365: rates)
    out = data.to_usd(df, "GBP")
    assert out["Close"].iloc[-1] == pytest.approx(250.0)
    assert (out["Volume"] == df["Volume"]).all()


def test_to_usd_handles_pence(monkeypatch):
    df = make_ohlcv(np.full(10, 930.0))  # 930 GBp = £9.30
    rates = pd.Series(1.35, index=df.index.normalize())
    monkeypatch.setattr(data, "fetch_fx", lambda pair, lookback_days=365: rates)
    out = data.to_usd(df, "GBp")
    assert out["Close"].iloc[-1] == pytest.approx(9.30 * 1.35)


def test_to_usd_fills_fx_holidays(monkeypatch):
    df = make_ohlcv(np.full(10, 100.0))
    rates = pd.Series(2.0, index=df.index.normalize()[:5])  # FX stops mid-series
    monkeypatch.setattr(data, "fetch_fx", lambda pair, lookback_days=365: rates)
    out = data.to_usd(df, "EUR")
    assert out["Close"].notna().all()
    assert out["Close"].iloc[-1] == pytest.approx(200.0)


def _dca_bot(tmp_path, weekday):
    cfg = BotConfig(
        symbols=["FAKE"],
        starting_cash=100,
        state_file=str(tmp_path / "state.json"),
        strategy=StrategyConfig(name="sma_crossover"),
        dca=DcaConfig(enabled=True, amount=500, currency="NOK",
                      weekday=weekday),
    )
    return TradingBot(cfg)


def test_dca_deposits_once_on_configured_day(tmp_path, monkeypatch):
    bot = _dca_bot(tmp_path, weekday=date.today().weekday())
    monkeypatch.setattr("smartcash_bot.bot.data.fx_rate", lambda pair: 0.10)
    bot._maybe_dca()
    assert bot.portfolio.cash == pytest.approx(100 + 50)  # 500 NOK * 0.10
    bot._maybe_dca()  # same day: no double deposit
    assert bot.portfolio.cash == pytest.approx(150)
    assert bot.portfolio.meta["last_dca_date"] == date.today().isoformat()


def test_dca_skips_other_weekdays(tmp_path, monkeypatch):
    bot = _dca_bot(tmp_path, weekday=(date.today().weekday() + 1) % 7)
    monkeypatch.setattr("smartcash_bot.bot.data.fx_rate", lambda pair: 0.10)
    bot._maybe_dca()
    assert bot.portfolio.cash == 100

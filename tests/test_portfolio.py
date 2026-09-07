import json

import pytest

from smartcash_bot.portfolio import Portfolio


def test_buy_and_sell_flow():
    p = Portfolio(starting_cash=10_000)
    p.buy("AAPL", 10, 100)
    assert p.cash == 9_000
    assert p.positions["AAPL"].qty == 10

    p.buy("AAPL", 10, 120)  # average up
    assert p.positions["AAPL"].avg_price == pytest.approx(110)

    p.sell("AAPL", 20, 130)
    assert "AAPL" not in p.positions
    assert p.cash == pytest.approx(10_000 - 1000 - 1200 + 2600)


def test_cannot_overspend_or_oversell():
    p = Portfolio(starting_cash=1_000)
    with pytest.raises(ValueError):
        p.buy("AAPL", 100, 100)
    with pytest.raises(ValueError):
        p.sell("AAPL", 1, 100)


def test_equity_and_unrealized_pnl():
    p = Portfolio(starting_cash=10_000)
    p.buy("MSFT", 10, 100)
    prices = {"MSFT": 110.0}
    assert p.equity(prices) == pytest.approx(9_000 + 1_100)
    assert p.unrealized_pnl(prices) == pytest.approx(100)


def test_state_persistence(tmp_path):
    state = tmp_path / "state.json"
    p = Portfolio(starting_cash=5_000, state_file=state)
    p.buy("NVDA", 5, 200)

    saved = json.loads(state.read_text())
    assert saved["cash"] == 4_000

    p2 = Portfolio(starting_cash=5_000, state_file=state)
    assert p2.cash == 4_000
    assert p2.positions["NVDA"].qty == 5
    assert len(p2.trades) == 1

from smartcash_bot.config import RiskConfig
from smartcash_bot.portfolio import Portfolio
from smartcash_bot.risk import RiskManager


def make_rm(**kw):
    return RiskManager(RiskConfig(**kw))


def test_position_size_respects_max_pct():
    rm = make_rm(max_position_pct=0.10)
    p = Portfolio(starting_cash=100_000)
    qty = rm.position_size(p, price=100, prices={})
    assert qty == 100  # 10% of 100k = 10k / $100


def test_position_size_capped_by_cash():
    rm = make_rm(max_position_pct=0.50)
    p = Portfolio(starting_cash=10_000)
    p.buy("AAPL", 90, 100)  # cash now 1,000, equity ~10,000
    qty = rm.position_size(p, price=100, prices={"AAPL": 100})
    assert qty == 10  # budget 5,000 but only 1,000 cash


def test_max_positions_blocks_new_entries():
    rm = make_rm(max_positions=1)
    p = Portfolio(starting_cash=100_000)
    p.buy("AAPL", 1, 100)
    assert rm.position_size(p, price=50, prices={"AAPL": 100}) == 0


def test_stop_loss_and_take_profit_exits():
    rm = make_rm(stop_loss_pct=0.05, take_profit_pct=0.15)
    p = Portfolio(starting_cash=100_000)
    p.buy("LOSER", 10, 100)
    p.buy("WINNER", 10, 100)
    p.buy("FLAT", 10, 100)
    exits = dict(rm.check_exits(p, {"LOSER": 94, "WINNER": 116, "FLAT": 101}))
    assert exits == {"LOSER": "stop_loss", "WINNER": "take_profit"}


def test_daily_loss_circuit_breaker():
    rm = make_rm(max_daily_loss_pct=0.03)
    assert rm.daily_loss_exceeded(100_000, 96_000)
    assert not rm.daily_loss_exceeded(100_000, 98_000)


def test_fractional_position_sizing():
    rm = make_rm(max_position_pct=0.10, allow_fractional=True)
    p = Portfolio(starting_cash=50)  # tiny account, expensive stock
    qty = rm.position_size(p, price=500, prices={})
    assert 0 < qty < 1
    assert qty * 500 <= 5.0 + 1e-6  # 10% of $50


def test_min_order_value_blocks_dust():
    rm = make_rm(max_position_pct=0.10, allow_fractional=True,
                 min_order_value=10.0)
    p = Portfolio(starting_cash=50)
    assert rm.position_size(p, price=500, prices={}) == 0

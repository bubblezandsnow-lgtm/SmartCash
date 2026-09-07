from smartcash_bot.backtest import run_backtest
from smartcash_bot.config import RiskConfig
from smartcash_bot.strategy import make_strategy


def test_backtest_runs_and_reports(trending_up):
    strategy = make_strategy("sma_crossover", {"fast": 10, "slow": 30})
    result = run_backtest(trending_up, strategy, starting_cash=50_000,
                          symbol="SYN")
    assert result.symbol == "SYN"
    assert result.num_trades > 0
    assert result.ending_equity > 0
    assert 0 <= result.max_drawdown_pct <= 100
    assert result.equity_curve is not None
    assert len(result.equity_curve) == len(trending_up) - 1
    # equity curve starts near starting cash
    assert abs(result.equity_curve.iloc[0] - 50_000) / 50_000 < 0.15
    assert "Backtest SYN" in result.summary()


def test_backtest_profits_on_clean_uptrend(trending_up):
    # Full allocation on an engineered uptrend with wide stops should profit.
    strategy = make_strategy("sma_crossover", {"fast": 10, "slow": 30})
    risk = RiskConfig(max_position_pct=1.0, stop_loss_pct=0.5,
                      take_profit_pct=10.0)
    result = run_backtest(trending_up, strategy, starting_cash=50_000,
                          risk=risk, symbol="SYN")
    assert result.total_return_pct > 0


def test_backtest_no_signals_no_trades(choppy):
    # A very long SMA pair on limited data produces no crossovers.
    strategy = make_strategy("sma_crossover", {"fast": 280, "slow": 299})
    result = run_backtest(choppy, strategy, symbol="SYN")
    assert result.num_trades == 0
    assert result.ending_equity == result.starting_cash

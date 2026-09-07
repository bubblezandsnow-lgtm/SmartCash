"""Command-line interface for the SmartCash trading bot.

Usage:
    python -m smartcash_bot run                 # continuous trading loop
    python -m smartcash_bot once                # single evaluation cycle
    python -m smartcash_bot backtest AAPL       # backtest configured strategy
    python -m smartcash_bot status              # show portfolio state
    python -m smartcash_bot strategies          # list available strategies
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import data
from .backtest import run_backtest
from .bot import TradingBot
from .config import load_config
from .portfolio import Portfolio
from .strategy import STRATEGIES, make_strategy


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_run(args, cfg) -> int:
    bot = TradingBot(cfg)
    if args.once:
        bot.run_cycle()
    else:
        bot.run_forever()
    return 0


def cmd_backtest(args, cfg) -> int:
    strategy = make_strategy(args.strategy or cfg.strategy.name,
                             cfg.strategy.params)
    exit_code = 0
    for symbol in args.symbols or cfg.symbols:
        try:
            df = data.fetch_history(symbol, args.days, cfg.interval)
        except Exception as exc:
            print(f"Could not fetch {symbol}: {exc}", file=sys.stderr)
            exit_code = 1
            continue
        result = run_backtest(df, strategy, cfg.starting_cash, cfg.risk,
                              symbol=symbol)
        print(result.summary())
        print()
    return exit_code


def cmd_status(args, cfg) -> int:
    portfolio = Portfolio(cfg.starting_cash, cfg.state_file)
    print(f"Cash: ${portfolio.cash:,.2f} (started ${portfolio.starting_cash:,.2f})")
    if not portfolio.positions:
        print("No open positions.")
    else:
        prices = {}
        for sym in portfolio.positions:
            try:
                prices[sym] = data.latest_price(sym)
            except Exception:
                pass
        print(f"{'Symbol':<8}{'Qty':>10}{'Avg Price':>12}{'Last':>12}{'P&L':>12}")
        for sym, pos in portfolio.positions.items():
            last = prices.get(sym, pos.avg_price)
            pnl = pos.qty * (last - pos.avg_price)
            print(f"{sym:<8}{pos.qty:>10.0f}{pos.avg_price:>12.2f}"
                  f"{last:>12.2f}{pnl:>+12.2f}")
        print(f"Total equity: ${portfolio.equity(prices):,.2f}")
    if portfolio.trades:
        print(f"\nLast trades:")
        for t in portfolio.trades[-10:]:
            print(f"  {t.timestamp}  {t.side.upper():<4} {t.symbol:<6} "
                  f"qty={t.qty:.0f} @ ${t.price:.2f} ({t.reason})")
    return 0


def cmd_strategies(args, cfg) -> int:
    for name in sorted(STRATEGIES):
        print(f"  {name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="smartcash_bot",
                                     description="SmartCash stock trading bot")
    parser.add_argument("-c", "--config", help="Path to config.yaml")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run the trading loop")
    p_run.add_argument("--once", action="store_true",
                       help="Run a single cycle and exit")
    p_run.set_defaults(func=cmd_run)

    p_once = sub.add_parser("once", help="Run a single evaluation cycle")
    p_once.set_defaults(func=cmd_run, once=True)

    p_bt = sub.add_parser("backtest", help="Backtest a strategy on history")
    p_bt.add_argument("symbols", nargs="*", help="Symbols (default: config)")
    p_bt.add_argument("--strategy", help="Strategy name (default: config)")
    p_bt.add_argument("--days", type=int, default=730,
                      help="Days of history (default 730)")
    p_bt.set_defaults(func=cmd_backtest)

    p_status = sub.add_parser("status", help="Show portfolio state")
    p_status.set_defaults(func=cmd_status)

    p_strat = sub.add_parser("strategies", help="List available strategies")
    p_strat.set_defaults(func=cmd_strategies)

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    cfg = load_config(args.config)
    return args.func(args, cfg)


if __name__ == "__main__":
    raise SystemExit(main())

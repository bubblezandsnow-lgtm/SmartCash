# SmartCash

This website help young adults with all things finance from investing to taxes to loans. StartFinance will help you with all financial struggles to make your life easier

## SmartCash Trading Bot

A fully functional stock trading bot with real market data, four built-in
strategies, risk management, a backtester, and paper trading out of the box.

> ⚠️ **Disclaimer**: This bot is for education and paper trading. Trading
> real money is risky and past backtest performance does not predict future
> returns. Nothing here is financial advice. The default configuration is
> 100% simulated — no real money is ever at risk unless you deliberately
> connect a live broker account.

### Features

- **Real market data** — Yahoo Finance via `yfinance`, with an automatic
  fallback to Yahoo's chart API on networks where `yfinance` fails.
- **Four strategies** — `sma_crossover` (golden/death cross),
  `rsi_reversion` (buy oversold / sell overbought), `macd_momentum`
  (MACD/signal crossover), and `bollinger` (band mean-reversion). All
  parameters are configurable in `config.yaml`.
- **Risk management** — per-position sizing (max % of equity), max open
  positions, automatic stop-loss and take-profit exits, and a daily-loss
  circuit breaker that halts new entries after a bad day.
- **Backtester** — replays any strategy over history with the same risk
  rules as live trading (signals execute at the next bar's open — no
  look-ahead bias) and reports total return vs. buy & hold, max drawdown,
  annualized Sharpe ratio, trade count, and win rate.
- **Paper trading** — a simulated portfolio persisted to
  `portfolio_state.json`, filled at real market prices.
- **Optional Alpaca broker** — set `broker: alpaca` plus `ALPACA_KEY_ID`
  and `ALPACA_SECRET_KEY` environment variables to route orders to Alpaca
  (their paper endpoint by default).

### Quick start

```bash
pip install -r requirements.txt

# Backtest the configured strategy on 2 years of real data
python -m smartcash_bot backtest AAPL MSFT

# Try a different strategy
python -m smartcash_bot backtest NVDA --strategy rsi_reversion --days 365

# Run one paper-trading evaluation cycle against live prices
python -m smartcash_bot once

# Run the continuous trading loop (Ctrl-C to stop)
python -m smartcash_bot run

# Show your paper portfolio, P&L, and recent trades
python -m smartcash_bot status

# List available strategies
python -m smartcash_bot strategies
```

### Configuration

Everything lives in [`config.yaml`](config.yaml): symbols to trade, bar
interval, starting cash, poll frequency, strategy + parameters, and all
risk limits. Broker API keys are read **only** from environment variables,
never from the config file.

### How a trading cycle works

1. Fetch price history for every configured symbol.
2. Mark the portfolio to market and roll the daily loss tracker.
3. Run protective exits first — stop-loss and take-profit always fire,
   even when trading is halted.
4. Check the daily circuit breaker; if today's drawdown exceeds the limit,
   no new positions are opened until tomorrow.
5. Compute the strategy signal on the latest bar for each symbol and
   buy/sell through the configured broker, sized by the risk manager.

### Project layout

```
smartcash_bot/
  config.py      # YAML + env config loading
  data.py        # market data (yfinance + chart-API fallback)
  indicators.py  # SMA, EMA, RSI, MACD, Bollinger bands
  strategy.py    # the four strategies + registry
  portfolio.py   # paper portfolio with JSON persistence
  risk.py        # position sizing, stops, circuit breaker
  broker.py      # paper broker + optional Alpaca REST broker
  backtest.py    # bar-by-bar backtester with performance metrics
  bot.py         # live orchestration loop
  cli.py         # command-line interface
tests/           # 24 unit + integration tests (pytest)
config.yaml      # bot configuration
```

### Running the tests

```bash
python -m pytest tests/
```

"""Seed the paper portfolio from the real Harry Pie holdings (2026-09-07).

Each holding's NOK market value and P/L%% come from the Trading 212 app.
We convert value to USD at the live NOK/USD rate, derive fractional share
counts from live USD prices, and back out the average cost from the P/L%%.

Run from the repo root:  python scripts/seed_harry_pie.py
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from smartcash_bot import data
from smartcash_bot.config import load_config
from smartcash_bot.portfolio import Portfolio, Position

# The actual pie total; per-holding values below only set the weights and
# are rescaled proportionally so the seeded portfolio sums to this.
TARGET_TOTAL_NOK = 2700.0

# (symbol, relative value in NOK, unrealized P/L % as shown in the app)
HOLDINGS = [
    ("BABA",      33.05, -5.44),   # Alibaba
    ("LKNCY",     33.68, -3.63),   # Luckin Coffee
    ("MPNGY",     35.97,  2.92),   # Meituan
    ("NVO",       35.41,  1.32),   # Novo Nordisk
    ("RHHBY",     34.47, -1.37),   # Roche
    ("SE",        32.77, -6.24),   # Sea
    ("000660.KS", 37.60,  7.58),   # SK hynix
    ("SPOT",      34.85, -0.29),   # Spotify
    ("WISE.L",    33.90, -3.00),   # Wise
    ("BUD",       29.89, -0.20),   # AB InBev
    ("BTI",       29.32, -2.10),   # British American Tobacco
    ("HEINY",     29.98,  0.10),   # Heineken
    ("JAPAY",     29.70, -0.83),   # Japan Tobacco
    ("PROSY",     28.79, -3.87),   # Prosus
    ("ABEV",      26.11,  4.61),   # Ambev
    ("KGC",        9.75, -2.30),   # Kinross Gold
]


def main() -> int:
    cfg = load_config("harry_pie.yaml")
    state_path = Path(cfg.state_file)
    if state_path.exists():
        state_path.unlink()

    nok_usd = data.fx_rate("NOKUSD=X")
    print(f"NOK/USD rate: {nok_usd:.4f}")

    scale = TARGET_TOTAL_NOK / sum(h[1] for h in HOLDINGS)
    print(f"Scaling holdings x{scale:.4f} to {TARGET_TOTAL_NOK:g} NOK total")

    portfolio = Portfolio(starting_cash=0.0, state_file=state_path)
    total_usd = 0.0
    for symbol, raw_value_nok, pl_pct in HOLDINGS:
        value_nok = raw_value_nok * scale
        df = data.fetch_history(symbol, lookback_days=14, interval="1d")
        currency = cfg.currencies.get(symbol, "USD")
        if currency != "USD":
            df = data.to_usd(df, currency, 14)
        price = float(df["Close"].iloc[-1])
        value_usd = value_nok * nok_usd
        qty = value_usd / price
        avg_price = price / (1 + pl_pct / 100)
        portfolio.positions[symbol] = Position(symbol, round(qty, 6),
                                               round(avg_price, 4))
        total_usd += value_usd
        print(f"  {symbol:<10} {qty:>10.6f} sh @ ${price:>8.2f} "
              f"(cost ${avg_price:.2f}, value ${value_usd:.2f})")

    # Their weekly buy already happened this week; next DCA is next Monday.
    portfolio.meta["last_dca_date"] = date.today().isoformat()
    portfolio.meta["seeded"] = {
        "date": date.today().isoformat(),
        "source": "Trading 212 'Harry Pie' screenshots",
        "nok_usd_rate": nok_usd,
        "total_value_nok": TARGET_TOTAL_NOK,
    }
    # Deposits so far ≈ current value minus unrealized P/L.
    invested = sum(v * scale / (1 + p / 100) for _, v, p in HOLDINGS)
    portfolio.starting_cash = round(invested * nok_usd, 2)
    portfolio.save()
    print(f"\nSeeded {len(HOLDINGS)} positions, ${total_usd:.2f} "
          f"(~{total_usd / nok_usd:.0f} NOK) -> {state_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Paper-trading portfolio with JSON persistence."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Position:
    symbol: str
    qty: float
    avg_price: float
    opened_at: str = field(default_factory=_now)

    @property
    def cost_basis(self) -> float:
        return self.qty * self.avg_price


@dataclass
class Trade:
    symbol: str
    side: str          # "buy" or "sell"
    qty: float
    price: float
    timestamp: str = field(default_factory=_now)
    reason: str = ""   # e.g. "signal", "stop_loss", "take_profit"

    @property
    def value(self) -> float:
        return self.qty * self.price


class Portfolio:
    """Tracks cash, positions, and trade history for paper trading."""

    def __init__(self, starting_cash: float = 100_000.0,
                 state_file: str | Path | None = None):
        self.cash = starting_cash
        self.starting_cash = starting_cash
        self.positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self.meta: dict = {}          # free-form persisted metadata (DCA dates etc.)
        self.state_file = Path(state_file) if state_file else None
        if self.state_file and self.state_file.exists():
            self._load()

    # ---- trading -----------------------------------------------------------

    def deposit(self, amount: float, note: str = "deposit") -> None:
        """Add cash to the account (e.g. a recurring DCA contribution)."""
        if amount <= 0:
            raise ValueError("Deposit must be positive")
        self.cash += amount
        self.meta.setdefault("deposits", []).append(
            {"timestamp": _now(), "amount": amount, "note": note})
        self.save()

    @property
    def total_deposited(self) -> float:
        """Starting cash plus all later deposits — the true cost basis."""
        return self.starting_cash + sum(
            d["amount"] for d in self.meta.get("deposits", []))

    def buy(self, symbol: str, qty: float, price: float,
            reason: str = "signal") -> Trade:
        cost = qty * price
        if qty <= 0:
            raise ValueError("Quantity must be positive")
        if cost > self.cash + 1e-9:
            raise ValueError(
                f"Insufficient cash: need ${cost:,.2f}, have ${self.cash:,.2f}")
        self.cash -= cost
        pos = self.positions.get(symbol)
        if pos:
            total_qty = pos.qty + qty
            pos.avg_price = (pos.cost_basis + cost) / total_qty
            pos.qty = total_qty
        else:
            self.positions[symbol] = Position(symbol, qty, price)
        trade = Trade(symbol, "buy", qty, price, reason=reason)
        self.trades.append(trade)
        self.save()
        return trade

    def sell(self, symbol: str, qty: float, price: float,
             reason: str = "signal") -> Trade:
        pos = self.positions.get(symbol)
        if not pos or pos.qty < qty - 1e-9:
            have = pos.qty if pos else 0
            raise ValueError(f"Cannot sell {qty} {symbol}: hold {have}")
        self.cash += qty * price
        pos.qty -= qty
        if pos.qty <= 1e-9:
            del self.positions[symbol]
        trade = Trade(symbol, "sell", qty, price, reason=reason)
        self.trades.append(trade)
        self.save()
        return trade

    # ---- valuation ---------------------------------------------------------

    def equity(self, prices: dict[str, float]) -> float:
        """Total account value: cash + positions marked at given prices."""
        value = self.cash
        for sym, pos in self.positions.items():
            value += pos.qty * prices.get(sym, pos.avg_price)
        return value

    def unrealized_pnl(self, prices: dict[str, float]) -> float:
        return sum(
            pos.qty * (prices.get(sym, pos.avg_price) - pos.avg_price)
            for sym, pos in self.positions.items()
        )

    # ---- persistence -------------------------------------------------------

    def save(self) -> None:
        if not self.state_file:
            return
        state = {
            "cash": self.cash,
            "starting_cash": self.starting_cash,
            "positions": [asdict(p) for p in self.positions.values()],
            "trades": [asdict(t) for t in self.trades],
            "meta": self.meta,
        }
        self.state_file.write_text(json.dumps(state, indent=2))

    def _load(self) -> None:
        state = json.loads(self.state_file.read_text())
        self.cash = state["cash"]
        self.starting_cash = state.get("starting_cash", self.cash)
        self.positions = {
            p["symbol"]: Position(**p) for p in state.get("positions", [])
        }
        self.trades = [Trade(**t) for t in state.get("trades", [])]
        self.meta = state.get("meta", {})

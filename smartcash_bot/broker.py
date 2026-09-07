"""Broker interfaces: built-in paper broker, plus optional Alpaca REST broker.

The paper broker executes against the local Portfolio at real market prices.
The Alpaca broker submits real orders to Alpaca's API — pointed at their
paper endpoint by default; only use a live endpoint deliberately, with your
own credentials, and with money you can afford to lose.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from .config import BotConfig
from .portfolio import Portfolio, Trade

log = logging.getLogger(__name__)


class Broker(ABC):
    @abstractmethod
    def buy(self, symbol: str, qty: float, price: float, reason: str) -> Trade | None: ...

    @abstractmethod
    def sell(self, symbol: str, qty: float, price: float, reason: str) -> Trade | None: ...


class PaperBroker(Broker):
    """Fills orders instantly at the provided market price."""

    def __init__(self, portfolio: Portfolio):
        self.portfolio = portfolio

    def buy(self, symbol, qty, price, reason="signal"):
        trade = self.portfolio.buy(symbol, qty, price, reason)
        log.info("PAPER BUY  %-6s qty=%s @ $%.2f (%s)", symbol, qty, price, reason)
        return trade

    def sell(self, symbol, qty, price, reason="signal"):
        trade = self.portfolio.sell(symbol, qty, price, reason)
        log.info("PAPER SELL %-6s qty=%s @ $%.2f (%s)", symbol, qty, price, reason)
        return trade


class AlpacaBroker(Broker):
    """Submits market orders to Alpaca and mirrors fills into the local Portfolio.

    Requires ALPACA_KEY_ID and ALPACA_SECRET_KEY in the environment.
    """

    def __init__(self, portfolio: Portfolio, config: BotConfig):
        if not (config.alpaca_key_id and config.alpaca_secret):
            raise ValueError(
                "Alpaca broker selected but ALPACA_KEY_ID / ALPACA_SECRET_KEY "
                "are not set in the environment")
        self.portfolio = portfolio
        self.base_url = config.alpaca_base_url.rstrip("/")
        self._headers = {
            "APCA-API-KEY-ID": config.alpaca_key_id,
            "APCA-API-SECRET-KEY": config.alpaca_secret,
        }

    def _submit(self, symbol: str, qty: float, side: str) -> dict:
        import requests

        resp = requests.post(
            f"{self.base_url}/v2/orders",
            headers=self._headers,
            json={
                "symbol": symbol,
                "qty": str(qty),
                "side": side,
                "type": "market",
                "time_in_force": "day",
            },
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def buy(self, symbol, qty, price, reason="signal"):
        order = self._submit(symbol, qty, "buy")
        log.info("ALPACA BUY %s qty=%s order_id=%s", symbol, qty, order.get("id"))
        # Mirror at the observed price; actual fill price may differ slightly.
        return self.portfolio.buy(symbol, qty, price, reason)

    def sell(self, symbol, qty, price, reason="signal"):
        order = self._submit(symbol, qty, "sell")
        log.info("ALPACA SELL %s qty=%s order_id=%s", symbol, qty, order.get("id"))
        return self.portfolio.sell(symbol, qty, price, reason)


def make_broker(name: str, portfolio: Portfolio, config: BotConfig) -> Broker:
    if name == "paper":
        return PaperBroker(portfolio)
    if name == "alpaca":
        return AlpacaBroker(portfolio, config)
    raise ValueError(f"Unknown broker {name!r} (use 'paper' or 'alpaca')")

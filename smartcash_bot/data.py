"""Market data access.

Primary source is yfinance; if that fails (some networks reset its TLS
stack), we fall back to Yahoo's public chart API via plain requests.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import pandas as pd

log = logging.getLogger(__name__)

_CHART_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# Yahoo chart API caps range per interval; map lookback days to a range token.
_RANGES = [(5, "5d"), (30, "1mo"), (90, "3mo"), (180, "6mo"),
           (365, "1y"), (730, "2y"), (1825, "5y"), (3650, "10y")]


def fetch_history(symbol: str, lookback_days: int = 365,
                  interval: str = "1d") -> pd.DataFrame:
    """Fetch OHLCV history for one symbol.

    Returns a DataFrame indexed by timestamp with columns:
    Open, High, Low, Close, Volume. Raises ValueError if no data is available.
    """
    try:
        return _fetch_yfinance(symbol, lookback_days, interval)
    except Exception as exc:
        log.debug("yfinance failed for %s (%s); trying chart API", symbol, exc)
    return _fetch_chart_api(symbol, lookback_days, interval)


def _fetch_yfinance(symbol: str, lookback_days: int,
                    interval: str) -> pd.DataFrame:
    import yfinance as yf

    start = datetime.now() - timedelta(days=lookback_days)
    df = yf.download(
        symbol,
        start=start.strftime("%Y-%m-%d"),
        interval=interval,
        auto_adjust=True,
        progress=False,
    )
    if df is None or df.empty:
        raise ValueError(f"No market data returned for {symbol!r}")
    # yfinance returns MultiIndex columns for multi-ticker downloads;
    # flatten for the single-ticker case.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def _fetch_chart_api(symbol: str, lookback_days: int,
                     interval: str) -> pd.DataFrame:
    import requests

    range_token = next((tok for days, tok in _RANGES if lookback_days <= days),
                       "max")
    resp = requests.get(
        _CHART_URL.format(symbol=symbol),
        params={"range": range_token, "interval": interval,
                "events": "div,split"},
        headers={"User-Agent": _UA},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json().get("chart", {})
    results = payload.get("result") or []
    if not results:
        err = (payload.get("error") or {}).get("description", "no data")
        raise ValueError(f"No market data returned for {symbol!r}: {err}")
    result = results[0]
    quote = result["indicators"]["quote"][0]
    idx = pd.to_datetime(result["timestamp"], unit="s")
    df = pd.DataFrame({
        "Open": quote["open"],
        "High": quote["high"],
        "Low": quote["low"],
        "Close": quote["close"],
        "Volume": quote["volume"],
    }, index=idx).dropna()

    # Adjust OHLC for splits/dividends when adjclose is available, matching
    # yfinance's auto_adjust behaviour.
    adj = result["indicators"].get("adjclose")
    if adj and adj[0].get("adjclose"):
        adjclose = pd.Series(adj[0]["adjclose"], index=idx).reindex(df.index)
        factor = (adjclose / df["Close"]).fillna(1.0)
        for col in ("Open", "High", "Low", "Close"):
            df[col] = df[col] * factor
    if df.empty:
        raise ValueError(f"No market data returned for {symbol!r}")
    return df


def fetch_fx(pair: str, lookback_days: int = 365) -> pd.Series:
    """Daily FX close series for a Yahoo pair like 'GBPUSD=X' or 'NOKUSD=X'."""
    return fetch_history(pair, lookback_days, "1d")["Close"]


def fx_rate(pair: str) -> float:
    """Latest FX rate for a Yahoo pair."""
    return float(fetch_fx(pair, lookback_days=7).iloc[-1])


def to_usd(df: pd.DataFrame, currency: str,
           lookback_days: int = 365) -> pd.DataFrame:
    """Convert an OHLCV frame quoted in `currency` to USD, per date.

    'GBp' (London pence) is converted to GBP first. Volume is untouched.
    """
    if currency.upper() == "USD":
        return df
    scale = 1.0
    cur = currency
    if currency == "GBp":
        scale, cur = 0.01, "GBP"
    rates = fetch_fx(f"{cur.upper()}USD=X", lookback_days)
    # Align FX to price dates (exchanges have different holidays and
    # intraday timestamps differ), matching on calendar date.
    rates.index = rates.index.normalize()
    rates = rates[~rates.index.duplicated(keep="last")].sort_index()
    aligned = rates.reindex(df.index.normalize(), method="ffill").bfill()
    aligned.index = df.index
    out = df.copy()
    for col in ("Open", "High", "Low", "Close"):
        out[col] = out[col] * aligned * scale
    return out


def latest_price(symbol: str) -> float:
    """Best-effort latest trade price for a symbol."""
    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        price = ticker.fast_info.get("last_price") or ticker.fast_info.get(
            "regular_market_price")
        if price:
            return float(price)
    except Exception:
        pass
    df = _fetch_chart_api(symbol, lookback_days=5, interval="1d")
    return float(df["Close"].iloc[-1])

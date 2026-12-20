"""Stock quotes from Yahoo Finance's public chart endpoint (no API key).

Quotes are typically delayed up to ~15 minutes, which is fine for a ticker
display. Logos come from Financial Modeling Prep's free image CDN.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
LOGO_URL = "https://financialmodelingprep.com/image-stock/{symbol}.png"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}  # Yahoo rejects blank agents


@dataclass
class Quote:
    symbol: str
    name: str
    price: float
    previous_close: float
    currency: str
    market_state: str        # "open" or "closed"

    @property
    def change(self) -> float:
        return self.price - self.previous_close

    @property
    def change_pct(self) -> float:
        return self.change / self.previous_close * 100 if self.previous_close else 0.0


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def quote(symbol: str) -> Quote:
    """Latest price and change vs. the previous close, e.g. quote("AAPL")."""
    data = _get(CHART_URL.format(symbol=urllib.parse.quote(symbol)))
    result = (data.get("chart", {}).get("result") or [None])[0]
    if not result:
        err = data.get("chart", {}).get("error") or {}
        raise ValueError(f"{symbol}: {err.get('description', 'no data')}")
    meta = result["meta"]
    price = float(meta["regularMarketPrice"])
    prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)

    period = meta.get("currentTradingPeriod", {}).get("regular", {})
    now = meta.get("regularMarketTime", 0)
    state = "open" if period.get("start", 0) <= now < period.get("end", 0) else "closed"
    return Quote(
        symbol=symbol.upper(),
        name=meta.get("shortName") or meta.get("longName") or symbol.upper(),
        price=price,
        previous_close=prev,
        currency=meta.get("currency", "USD"),
        market_state=state,
    )


def logo_url(symbol: str) -> str:
    return LOGO_URL.format(symbol=urllib.parse.quote(symbol.upper()))

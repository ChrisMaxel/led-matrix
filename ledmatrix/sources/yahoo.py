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


# -- market movers ----------------------------------------------------------------------------

SCREENER_URL = ("https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
                "?scrIds={list}&count={count}")
MOVER_LISTS = {"gainers": "day_gainers", "losers": "day_losers", "active": "most_actives",
               "market-cap": "largest_market_cap"}


@dataclass
class Mover:
    symbol: str
    name: str
    price: float
    change_pct: float
    market_cap: float        # dollars (0 if unknown)
    currency: str = "USD"


def movers(kind: str, count: int = 16) -> list[Mover]:
    """Today's top gainers, losers, most traded, or largest companies (US stocks), from
    Yahoo's ready-made stock screens. kind: gainers, losers, active or market-cap."""
    data = _get(SCREENER_URL.format(list=MOVER_LISTS[kind], count=max(1, min(50, count))))
    result = (data.get("finance", {}).get("result") or [{}])[0]
    out = []
    for q in result.get("quotes", [])[:count]:
        price = q.get("regularMarketPrice")
        if price is None or not q.get("symbol"):
            continue
        out.append(Mover(
            symbol=q["symbol"],
            name=q.get("displayName") or q.get("shortName") or q["symbol"],
            price=float(price),
            change_pct=float(q.get("regularMarketChangePercent") or 0.0),
            market_cap=float(q.get("marketCap") or 0.0),
            currency=q.get("currency") or "USD",
        ))
    if not out:
        raise ValueError("no stocks in that list right now")
    return out

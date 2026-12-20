"""Cryptocurrency prices, logos and the last 7 days' prices from CoinGecko's free API (no key)."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

MARKETS = "https://api.coingecko.com/api/v3/coins/markets"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)", "Accept": "application/json"}
# Coins pegged to the dollar: always $1.00, so they're skipped in the "top coins" list.
STABLECOINS = {"USDT", "USDC", "DAI", "FDUSD", "TUSD", "USDE", "PYUSD", "USDS", "BUSD", "USDD", "USD1",
               "RLUSD", "USDP", "GUSD", "FRAX", "LUSD", "USDTB", "BSC-USD", "USDX"}


@dataclass
class Coin:
    id: str              # "bitcoin"
    symbol: str          # "BTC"
    name: str            # "Bitcoin"
    price: float         # US dollars
    change_pct: float    # last 24 hours
    rank: int
    image_url: str
    week: list[float] = field(default_factory=list)   # hourly prices over the last 7 days


def _get(params: dict) -> list:
    url = MARKETS + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.load(resp)
    if not isinstance(data, list):
        raise ValueError((data.get("status") or {}).get("error_message") or "CoinGecko said no")
    return data


def coins(top: int = 3, symbols: list[str] | None = None) -> list[Coin]:
    """The top coins by market value, or the ones you name by symbol (BTC, ETH, DOGE...)."""
    params = {"vs_currency": "usd", "sparkline": "true", "price_change_percentage": "24h"}
    if symbols:
        params["symbols"] = ",".join(s.lower() for s in symbols)
        params["per_page"] = 50
    else:
        params.update({"order": "market_cap_desc", "per_page": max(1, min(25, top)) + 12, "page": 1})
    out = []
    for c in _get(params):
        out.append(Coin(
            id=c.get("id", ""),
            symbol=str(c.get("symbol", "")).upper(),
            name=c.get("name", ""),
            price=float(c.get("current_price") or 0.0),
            change_pct=float(c.get("price_change_percentage_24h") or 0.0),
            rank=int(c.get("market_cap_rank") or 999),
            image_url=c.get("image", ""),
            week=[float(p) for p in ((c.get("sparkline_in_7d") or {}).get("price") or []) if p is not None],
        ))
    if symbols:
        # Several coins can share a symbol: keep the biggest of each, in the order you listed.
        best: dict[str, Coin] = {}
        for c in sorted(out, key=lambda c: c.rank):
            best.setdefault(c.symbol, c)
        out = [best[s.upper()] for s in symbols if s.upper() in best]
    else:
        out = sorted((c for c in out if c.symbol not in STABLECOINS), key=lambda c: c.rank)[:top]
    if not out:
        raise ValueError("no coins found")
    return out

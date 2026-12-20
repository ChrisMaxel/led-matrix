"""Steam store specials (no API key).

The store's featured "Specials" list gives the top games on sale; Steam's store
browse API adds each game's review score and its small square icon.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

SPECIALS_URL = "https://store.steampowered.com/api/featuredcategories?cc={cc}&l=english"
ITEMS_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1?input_json={q}"
ICON_URL = "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{icon}.jpg"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}


@dataclass
class Deal:
    appid: int
    name: str
    discount_pct: int
    original: int          # cents
    final: int             # cents
    currency: str
    icon_url: str          # 32x32 game icon ("" if none)
    header_url: str        # 460x215 store banner, used when there's no icon
    review_label: str      # e.g. "Very Positive" ("" if not enough reviews)
    review_score: int      # 1 (overwhelmingly negative) .. 9 (overwhelmingly positive)
    review_pct: int        # % of reviews that are positive


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def top_specials(count: int = 3, country: str = "us") -> list[Deal]:
    """The top games on sale right now, in the order Steam features them."""
    items = _get(SPECIALS_URL.format(cc=country))["specials"]["items"]
    items = [i for i in items if i.get("type") == 0 and i.get("discounted")][:count]
    if not items:
        return []

    query = {"ids": [{"appid": i["id"]} for i in items],
             "context": {"language": "english", "country_code": country.upper()},
             "data_request": {"include_reviews": True, "include_assets": True}}
    extra = {}
    try:
        data = _get(ITEMS_URL.format(q=urllib.parse.quote(json.dumps(query))))
        extra = {s.get("appid"): s for s in data.get("response", {}).get("store_items", [])}
    except Exception:
        pass  # reviews and icons are extras: still show the prices

    deals = []
    for i in items:
        info = extra.get(i["id"], {})
        reviews = (info.get("reviews") or {}).get("summary_filtered") or {}
        icon = (info.get("assets") or {}).get("community_icon", "")
        deals.append(Deal(
            appid=i["id"],
            name=i.get("name", ""),
            discount_pct=int(i.get("discount_percent") or 0),
            original=int(i.get("original_price") or 0),
            final=int(i.get("final_price") or 0),
            currency=i.get("currency", "USD"),
            icon_url=ICON_URL.format(appid=i["id"], icon=icon) if icon else "",
            header_url=i.get("header_image", ""),
            review_label=reviews.get("review_score_label", ""),
            review_score=int(reviews.get("review_score") or 0),
            review_pct=int(reviews.get("percent_positive") or 0),
        ))
    return deals

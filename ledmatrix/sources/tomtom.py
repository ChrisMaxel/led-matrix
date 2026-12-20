"""TomTom live-traffic routing (free tier: 2,500 requests/day). Needs an API key.

Docs: https://developer.tomtom.com/routing-api/documentation
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

BASE = "https://api.tomtom.com"
GEOCODE_CACHE = Path(__file__).resolve().parent.parent.parent / "assets" / "cache" / "geocode.json"

# Traffic levels used for coloring, matching the usual green / yellow / orange / red.
FREE, SLOW, CONGESTED, JAMMED = 0, 1, 2, 3


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.load(resp)


def geocode(address: str, key: str) -> tuple[float, float]:
    """Street address -> (lat, lon). Cached on disk so each address is looked up once."""
    cache = {}
    if GEOCODE_CACHE.exists():
        cache = json.loads(GEOCODE_CACHE.read_text())
    if address in cache:
        return tuple(cache[address])  # type: ignore[return-value]

    query = urllib.parse.quote(address)
    data = _get(f"{BASE}/search/2/geocode/{query}.json?key={key}&limit=1")
    if not data.get("results"):
        raise ValueError(f"address not found: {address}")
    pos = data["results"][0]["position"]
    cache[address] = [pos["lat"], pos["lon"]]
    GEOCODE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    GEOCODE_CACHE.write_text(json.dumps(cache, indent=1))
    return pos["lat"], pos["lon"]


@dataclass
class Route:
    points: list[tuple[float, float]]        # (lat, lon) along the route
    levels: list[int]                        # traffic level of each segment (len = points - 1)
    length_m: float
    travel_s: int                            # with current traffic
    free_flow_s: int                         # with no traffic
    delay_s: int


def _level(section: dict) -> int:
    """TomTom traffic section -> FREE/SLOW/CONGESTED/JAMMED."""
    if section.get("simpleCategory") == "ROAD_CLOSURE":
        return JAMMED
    magnitude = section.get("magnitudeOfDelay", 0)
    return {1: SLOW, 2: CONGESTED, 3: JAMMED, 4: JAMMED}.get(magnitude, SLOW)


def route(start: tuple[float, float], end: tuple[float, float], key: str) -> Route:
    """Fastest driving route right now, with live traffic along it."""
    locations = f"{start[0]},{start[1]}:{end[0]},{end[1]}"
    params = urllib.parse.urlencode({
        "key": key,
        "traffic": "true",
        "travelMode": "car",
        "routeType": "fastest",
        "sectionType": "traffic",
        "computeTravelTimeFor": "all",
    })
    data = _get(f"{BASE}/routing/1/calculateRoute/{locations}/json?{params}")
    r = data["routes"][0]
    points = [(p["latitude"], p["longitude"]) for leg in r["legs"] for p in leg["points"]]

    levels = [FREE] * max(0, len(points) - 1)
    for section in r.get("sections", []):
        if section.get("sectionType") != "TRAFFIC":
            continue
        lvl = _level(section)
        for i in range(section.get("startPointIndex", 0), min(section.get("endPointIndex", 0), len(levels))):
            levels[i] = max(levels[i], lvl)

    s = r["summary"]
    travel = int(s["travelTimeInSeconds"])
    free_flow = int(s.get("noTrafficTravelTimeInSeconds", travel - s.get("trafficDelayInSeconds", 0)))
    # TomTom's trafficDelayInSeconds only counts incidents (crashes, closures), so
    # ordinary rush-hour slowness shows as 0. The real delay vs. empty roads is:
    delay = max(int(s.get("trafficDelayInSeconds", 0)), travel - free_flow)
    return Route(
        points=points,
        levels=levels,
        length_m=float(s["lengthInMeters"]),
        travel_s=travel,
        free_flow_s=free_flow,
        delay_s=max(0, delay),
    )

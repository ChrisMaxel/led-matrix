"""Place name or ZIP code -> latitude/longitude, via Open-Meteo's free geocoder.

    lookup("Green Bay, WI")  lookup("54304")  lookup("Naples, Florida")
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

URL = "https://geocoding-api.open-meteo.com/v1/search"

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


@dataclass
class Place:
    name: str
    region: str        # state, or province/region outside the US
    country: str
    latitude: float
    longitude: float

    @property
    def label(self) -> str:
        return ", ".join(p for p in (self.name, self.region, self.country) if p)


def lookup(query: str, count: int = 6) -> list[Place]:
    """Best matches first. 'City, ST' narrows to that state; a 5-digit ZIP searches the US."""
    query = query.strip()
    name, _, where = (part.strip() for part in query.partition(","))
    params = {"name": name, "count": 20 if where else count, "language": "en", "format": "json"}
    if name.isdigit() and len(name) == 5:
        params["countryCode"] = "US"
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "ledmatrix ticker"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        results = json.load(resp).get("results") or []
    places = [Place(r.get("name", ""), r.get("admin1", ""), r.get("country_code", ""),
                    round(r["latitude"], 4), round(r["longitude"], 4)) for r in results]
    if where:
        state = STATES.get(where.upper(), where).lower()
        places = [p for p in places if p.region.lower() == state or p.country.lower() == where.lower()] or places
    return places[:count]

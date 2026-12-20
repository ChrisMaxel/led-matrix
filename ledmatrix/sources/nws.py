"""Active weather alerts from the US National Weather Service (free, no key).

https://www.weather.gov/documentation/services-web-api
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from datetime import datetime

URL = "https://api.weather.gov/alerts/active?point={lat:.4f},{lon:.4f}"
HEADERS = {"User-Agent": "ledmatrix-ticker (personal LED display)", "Accept": "application/geo+json"}
SEVERITY = ["Unknown", "Minor", "Moderate", "Severe", "Extreme"]


@dataclass
class WeatherAlert:
    id: str
    event: str            # e.g. "Tornado Warning"
    severity: str         # Minor, Moderate, Severe, Extreme
    headline: str
    area: str             # e.g. "Cobb; Fulton"
    ends: datetime | None

    @property
    def rank(self) -> int:
        return SEVERITY.index(self.severity) if self.severity in SEVERITY else 0


def _time(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def active_alerts(lat: float, lon: float) -> list[WeatherAlert]:
    """Alerts for this spot right now, most severe first."""
    req = urllib.request.Request(URL.format(lat=lat, lon=lon), headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        features = json.load(resp).get("features", [])
    alerts = []
    for f in features:
        p = f.get("properties", {})
        if p.get("status", "Actual") != "Actual" or p.get("messageType") == "Cancel":
            continue
        alerts.append(WeatherAlert(
            id=p.get("id", f.get("id", "")),
            event=p.get("event", "Weather Alert"),
            severity=p.get("severity", "Unknown"),
            headline=p.get("headline", ""),
            area=p.get("areaDesc", ""),
            ends=_time(p.get("ends") or p.get("expires")),
        ))
    return sorted(alerts, key=lambda a: -a.rank)

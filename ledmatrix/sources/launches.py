"""Upcoming rocket launches from The Space Devs' Launch Library 2 (free, no key; 15
requests an hour, so the screen checks every 30 minutes)."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from datetime import datetime

URL = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=30&mode=normal"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}


@dataclass
class Launch:
    name: str            # "Falcon 9 Block 5 | Starlink Group 10-12"
    provider: str        # "SpaceX"
    provider_short: str  # "SpX"
    rocket: str          # "Falcon 9", "Starship", "Electron"...
    family: str          # "Falcon", "Starship", "Electron"...
    mission: str
    agencies: list[str]  # who it's for, e.g. ["NASA"]
    pad: str             # "Cape Canaveral, FL, USA"
    net: datetime        # "no earlier than": the launch time
    precision: str       # "Second", "Minute", "Hour", "Day", "Month"...
    status: str          # "Go", "TBD", "TBC", "Hold", "In Flight", "Success"...


def upcoming() -> list[Launch]:
    req = urllib.request.Request(URL, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    out = []
    for r in data.get("results", []):
        cfg = (r.get("rocket") or {}).get("configuration") or {}
        families = cfg.get("families") or []
        lsp = r.get("launch_service_provider") or {}
        mission = r.get("mission") or {}
        pad = r.get("pad") or {}
        out.append(Launch(
            name=r.get("name", ""),
            provider=lsp.get("name", ""),
            provider_short=lsp.get("abbrev", ""),
            rocket=cfg.get("name", ""),
            family=(families[0].get("name") if families and isinstance(families[0], dict) else "") or cfg.get("family", ""),
            mission=mission.get("name") or r.get("name", "").partition("|")[2].strip(),
            agencies=[a.get("name", "") for a in mission.get("agencies") or []] +
                     [a.get("abbrev", "") for a in mission.get("agencies") or []],
            pad=(pad.get("location") or {}).get("name", "") or pad.get("name", ""),
            net=datetime.fromisoformat(r["net"].replace("Z", "+00:00")),
            precision=(r.get("net_precision") or {}).get("name", "Second"),
            status=(r.get("status") or {}).get("abbrev", ""),
        ))
    return out

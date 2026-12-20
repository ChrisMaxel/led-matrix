"""Upcoming rocket launches from The Space Devs' Launch Library 2 (free, no key; 15
requests an hour, so the screen checks every 30 minutes)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime

URL = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=30&mode=normal"
AGENCY = "https://ll.thespacedevs.com/2.3.0/agencies/{id}/"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}


@dataclass
class Launch:
    name: str            # "Falcon 9 Block 5 | Starlink Group 10-12"
    provider: str        # "SpaceX"
    provider_id: int     # Launch Library's id for the provider (its logo: agency_logo())
    provider_short: str  # "SpX"
    rocket: str          # "Falcon 9", "Starship", "Electron"...
    family: str          # "Falcon", "Starship", "Electron"...
    mission: str
    agencies: list[str]  # who it's for, e.g. ["NASA"]
    pad: str             # "Cape Canaveral, FL, USA"
    net: datetime        # "no earlier than": the launch time
    precision: str       # "Second", "Minute", "Hour", "Day", "Month"...
    status: str          # "Go", "TBD", "TBC", "Hold", "In Flight", "Success"...
    agency_logos: dict[str, str] = field(default_factory=dict)   # who it's for: abbreviation -> logo URL


CACHE_SECONDS = 20 * 60      # restarts within this long reuse the last list (the limit is per hour)


def _fetch_list() -> dict:
    """The upcoming-launches list, from the cache when it's fresh. If Launch Library says
    "too many requests" (15 an hour, shared by everything on your home network), the last
    list it sent is used instead."""
    from ..logos import ASSET_DIR

    path = ASSET_DIR / "cache" / "launches.json"
    try:
        if time.time() - path.stat().st_mtime < CACHE_SECONDS:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    try:
        req = urllib.request.Request(URL, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 429 and path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        raise
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return json.loads(raw)


def upcoming() -> list[Launch]:
    data = _fetch_list()
    out = []
    for r in data.get("results", []):
        cfg = (r.get("rocket") or {}).get("configuration") or {}
        families = cfg.get("families") or []
        lsp = r.get("launch_service_provider") or {}
        mission = r.get("mission") or {}
        pad = r.get("pad") or {}
        logos = {}
        for a in mission.get("agencies") or []:
            logo = a.get("logo") if isinstance(a.get("logo"), dict) else {}
            if a.get("abbrev") and logo.get("image_url"):
                logos[a["abbrev"]] = logo["image_url"]
        out.append(Launch(
            name=r.get("name", ""),
            provider=lsp.get("name", ""),
            provider_id=int(lsp.get("id") or 0),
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
            agency_logos=logos,
        ))
    return out


def agency_logo(agency_id: int) -> str:
    """The logo image of a launch company or space agency."""
    req = urllib.request.Request(AGENCY.format(id=agency_id), headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    logo = data.get("logo")
    return (logo or {}).get("image_url", "") if isinstance(logo, dict) else (data.get("logo_url") or "")

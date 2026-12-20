"""Bible verse of the day.

First choice is the Bible App's (YouVersion) verse of the day, read from the
bible.com page's preview tags. That isn't an official API, so if it ever stops
working, BibleGateway's free verse-of-the-day feed is used instead.
"""

from __future__ import annotations

import html
import json
import re
import urllib.request
from dataclasses import dataclass

BIBLE_APP_URL = "https://www.bible.com/verse-of-the-day"
GATEWAY_URL = "https://www.biblegateway.com/votd/get/?format=json&version={version}"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}


@dataclass
class Verse:
    reference: str      # e.g. "Isaiah 26:3"
    text: str
    source: str         # "Bible App" or "BibleGateway"


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _clean(text: str) -> str:
    return " ".join(html.unescape(text).split()).strip(" “”\"")


def bible_app() -> Verse:
    page = _get(BIBLE_APP_URL)
    title = re.search(r"<title>Verse of the Day - (.+?) - Bible App</title>", page)
    desc = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]+)"', page, re.S)
    if not title or not desc:
        raise ValueError("Bible App page format changed")
    reference = _clean(title.group(1))
    text = _clean(desc.group(1))
    if text.startswith(reference):
        text = text[len(reference):].strip()
    return Verse(reference, text, "Bible App")


def bible_gateway(version: str = "NIV") -> Verse:
    votd = json.loads(_get(GATEWAY_URL.format(version=version)))["votd"]
    return Verse(_clean(votd["reference"]), _clean(votd.get("text") or votd["content"]), "BibleGateway")


def verse_of_the_day(version: str = "NIV") -> Verse:
    try:
        return bible_app()
    except Exception:
        return bible_gateway(version)

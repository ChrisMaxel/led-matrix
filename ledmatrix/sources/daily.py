"""Daily learning: Merriam-Webster's word of the day, Wikipedia's "on this day" (history
and sports history), Open Trivia DB questions, and flags from flagcdn.com. No keys."""

from __future__ import annotations

import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}
WOTD_FEED = "https://www.merriam-webster.com/wotd/feed/rss2"
ON_THIS_DAY = "https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/{kind}/{month:02d}/{day:02d}"
TRIVIA = "https://opentdb.com/api.php?amount={n}&type=multiple"
FLAG_CODES = "https://flagcdn.com/en/codes.json"
FLAG_IMAGE = "https://flagcdn.com/w160/{code}.png"

SPORT_WORDS = re.compile(
    r"\b(football|baseball|basketball|hockey|soccer|super bowl|world series|stanley cup|nba|nfl|mlb|nhl|"
    r"olympic|olympics|world cup|wimbledon|golf|tennis|boxing|heavyweight|marathon|packers|touchdown|"
    r"home run|no-hitter|grand slam|tour de france|indianapolis 500|daytona|formula one|quarterback|pitcher|"
    r"rugby|cricket|championship game|heisman|kentucky derby|triple crown|bowl game)\b", re.I)
ATHLETE = re.compile(r"(football|baseball|basketball|hockey|tennis|soccer) player|golfer|boxer|racing driver|"
                     r"footballer|sprinter|swimmer|quarterback|pitcher|skater|athlete", re.I)


def _get(url: str, timeout: float = 20) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


@dataclass
class Word:
    word: str
    part: str            # noun, verb, adjective...
    meaning: str


def word_of_the_day() -> Word:
    root = ET.fromstring(_get(WOTD_FEED))
    item = root.find("channel/item")
    if item is None:
        raise ValueError("no word today")
    desc = item.findtext("description") or ""
    part = re.search(r"<em>\s*([a-z ]+?)\s*</em>", desc)
    short = ""
    for child in item:
        if child.tag.endswith("shortdef"):
            short = child.text or ""
    if not short:                              # the first sentence of the explanation
        body = re.sub(r"<[^>]+>", " ", desc.split("</em><br />", 1)[-1])
        short = re.split(r"(?<=\.)\s", html.unescape(" ".join(body.split())))[0]
    short = re.sub(r"<[^>]+>", "", html.unescape(short)).strip()
    return Word((item.findtext("title") or "").strip(), part.group(1) if part else "", short)


@dataclass
class Moment:
    year: int
    text: str


def on_this_day(kind: str, when: date | None = None) -> list[Moment]:
    """kind: selected (notable events), events (all), births."""
    when = when or date.today()
    data = json.loads(_get(ON_THIS_DAY.format(kind=kind, month=when.month, day=when.day), timeout=30))
    out = []
    for e in data.get(kind, []):
        text = e.get("text", "")
        if kind == "births":
            pages = e.get("pages") or [{}]
            desc = pages[0].get("description", "")
            text = f"{text} ({desc})" if desc else text
        if text and e.get("year") is not None:
            out.append(Moment(int(e["year"]), text))
    return out


def sports_moments(when: date | None = None) -> list[Moment]:
    """Today in sports history: sporting events from Wikipedia's list, or else athletes
    born today."""
    events = [m for m in on_this_day("events", when) if SPORT_WORDS.search(m.text)]
    if events:
        return events
    births = [m for m in on_this_day("births", when) if ATHLETE.search(m.text)]
    return [Moment(m.year, "Born today: " + m.text) for m in births]


@dataclass
class Question:
    question: str
    choices: list[str]
    answer: str
    category: str


def trivia(n: int = 2) -> list[Question]:
    data = json.loads(_get(TRIVIA.format(n=max(1, min(10, n)))))
    out = []
    for q in data.get("results", []):
        answer = html.unescape(q["correct_answer"])
        choices = sorted([answer] + [html.unescape(a) for a in q.get("incorrect_answers", [])])
        out.append(Question(html.unescape(q["question"]), choices, answer, html.unescape(q.get("category", ""))))
    if not out:
        raise ValueError("no trivia today")
    return out


def flag_codes() -> dict[str, str]:
    """Country code -> name for every country's flag (not US states or groups)."""
    data = json.loads(_get(FLAG_CODES))
    return {code: name for code, name in data.items() if "-" not in code and code not in ("eu", "un")}


def flag_url(code: str) -> str:
    return FLAG_IMAGE.format(code=code)

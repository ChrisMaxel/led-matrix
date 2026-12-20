"""Icons found online by name, so screens can use any picture without shipping it.

An icon name (a traffic route's icon, the Bible screen's, [stocks.logos]) that isn't a
built-in icon or a PNG in assets/icons/ is looked up here:

    tennis                 the best-matching emoji (Twemoji's colorful flat art)
    tennis#2               the second match, #3 the third... when the first isn't right
    emoji:pizza            the same, said outright
    site:github.com        that website's own icon (#2 and #3 try other sources)

Emoji art is Twemoji (https://github.com/jdecked/twemoji, CC-BY 4.0) and the keyword
index is emojibase-data (MIT) with GitHub's shortcodes (:car:, :heart:), all from the
jsDelivr CDN. The index is downloaded once (about 600 KB) and kept, trimmed, in
assets/cache/. Website icons come
from Google's favicon service, DuckDuckGo's, or the site itself.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from .espn import download

ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "assets"
INDEX_URL = "https://cdn.jsdelivr.net/npm/emojibase-data@16.0.3/en/compact.json"
SHORTCODES_URL = "https://cdn.jsdelivr.net/npm/emojibase-data@16.0.3/en/shortcodes/github.json"
INDEX_FILE = ASSET_DIR / "cache" / "emoji-index-v2.json"
TWEMOJI_URL = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@16.0.1/assets/72x72/{code}.png"
COMPONENT_GROUP = 2                      # skin tones and hair pieces, not pictures of their own
SITE_SOURCES = (
    ("Google", "https://www.google.com/s2/favicons?domain={domain}&sz=128"),
    ("DuckDuckGo", "https://icons.duckduckgo.com/ip3/{domain}.ico"),
    ("the site", "https://{domain}/apple-touch-icon.png"),
)
DOMAIN = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")

_index: list[dict] | None = None
_lock = threading.Lock()


class NotFound(LookupError):
    pass


def parse(name: str) -> tuple[str, str, int] | None:
    """'tennis#2' -> ("emoji", "tennis", 2); 'site:x.com' -> ("site", "x.com", 1).
    None for names that can't be looked up online (a file path, say)."""
    text = (name or "").strip().lower()
    if not text or "/" in text.removeprefix("site:") or "\\" in text or text.endswith(".png"):
        return None
    text, _, number = text.partition("#")
    index = int(number) if number.strip().isdigit() and int(number) > 0 else 1
    if text.startswith("site:"):
        domain = text[5:].strip().removeprefix("https://").removeprefix("http://").removeprefix("www.")
        return ("site", domain, index) if DOMAIN.fullmatch(domain) else None
    text = text.removeprefix("emoji:").replace("-", " ").replace("_", " ").strip()
    return ("emoji", text, index) if text else None


# -- emoji -----------------------------------------------------------------------------

def _load_index() -> list[dict]:
    global _index
    with _lock:
        if _index is None:
            if not INDEX_FILE.exists():
                raw = json.loads(download(INDEX_URL))
                short = {}
                for code, names in json.loads(download(SHORTCODES_URL)).items():
                    short[_bare(code)] = names if isinstance(names, list) else [names]
                slim = [{"c": e["hexcode"], "l": e.get("label", ""), "t": e.get("tags", []), "o": e.get("order", 0),
                         "s": short.get(_bare(e["hexcode"]), [])}
                        for e in raw if "group" in e and e["group"] != COMPONENT_GROUP]
                INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
                INDEX_FILE.write_text(json.dumps(slim, separators=(",", ":")), encoding="utf-8")
            _index = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    return _index


def _bare(hexcode: str) -> str:
    """'2764-FE0F' -> '2764': the same emoji with or without its variation selector."""
    return "-".join(p for p in hexcode.upper().split("-") if p != "FE0F")


def emoji_matches(query: str) -> list[dict]:
    """Emoji for a word or two, best first: the exact name or GitHub shortcode ("car" is
    the automobile, "heart" the red heart), names holding the word, exact tags, then
    looser matches."""
    q = query.lower().strip()
    words = q.split()
    code = "_".join(words)
    ranked = []
    for e in _load_index():
        label = e["l"].lower()
        label_words = re.findall(r"[a-z0-9']+", label)
        tags = [t.lower() for t in e["t"]]
        shortcodes = e.get("s", [])
        if label == q or code in shortcodes:
            score = 0
        elif all(w in label_words for w in words):
            score = 1
        elif q in tags:
            score = 2
        elif any(all(w in sc.split("_") for w in words) for sc in shortcodes):
            score = 3
        elif all(w in tags for w in words):
            score = 4
        elif q in label:
            score = 5
        else:
            continue
        ranked.append((score, len(label_words), e["o"], e))
    ranked.sort(key=lambda r: r[:3])
    return [r[3] for r in ranked]


def _twemoji_code(hexcode: str) -> str:
    """Emojibase's "2764-FE0F" -> Twemoji's file name "2764" (it drops the FE0F
    variation selector, except inside a sequence joined with 200D)."""
    parts = hexcode.lower().split("-")
    if "200d" not in parts:
        parts = [p for p in parts if p != "fe0f"]
    return "-".join(parts)


# -- looking one up ----------------------------------------------------------------------

def describe(name: str) -> tuple[str, int, int]:
    """What an icon name finds, without downloading the picture: (what it is, which
    match, how many matches). For the web page's preview and its next/previous buttons."""
    parsed = parse(name)
    if parsed is None:
        raise NotFound(f"{name!r} can't be looked up online")
    kind, query, index = parsed
    if kind == "site":
        index = min(index, len(SITE_SOURCES))
        return f"{query} icon from {SITE_SOURCES[index - 1][0]}", index, len(SITE_SOURCES)
    matches = emoji_matches(query)
    if not matches:
        raise NotFound(f"no emoji matches {query!r}")
    index = min(index, len(matches))
    return f"emoji: {matches[index - 1]['l']}", index, len(matches)


def fetch(name: str) -> tuple[bytes, str, int, int]:
    """The picture for an icon name: (PNG/ICO bytes, what it is, which match, how many).
    Raises NotFound when there's no such match."""
    parsed = parse(name)
    if parsed is None:
        raise NotFound(f"{name!r} can't be looked up online")
    kind, query, index = parsed
    if kind == "site":
        label, url = SITE_SOURCES[min(index, len(SITE_SOURCES)) - 1]
        return download(url.format(domain=query)), f"{query} icon from {label}", min(index, len(SITE_SOURCES)), len(SITE_SOURCES)
    matches = emoji_matches(query)
    if not matches:
        raise NotFound(f"no emoji matches {query!r}")
    index = min(index, len(matches))
    match = matches[index - 1]
    return download(TWEMOJI_URL.format(code=_twemoji_code(match["c"]))), f"emoji: {match['l']}", index, len(matches)

"""Daily learning: a word of the day, a quote, a flag, history and sports history from
this day, trivia, and a phrase in another language. Pick which on the web page. Each is
a card with an icon:

    [icon] WORD OF THE DAY  REPARTEE  noun
    [icon] a quick, witty reply; clever conversation
"""

from __future__ import annotations

import random
from datetime import date

from ...canvas import Canvas, Color
from ...daily_lists import LANGUAGES, PHRASES, QUOTES, WORDS
from ...fonts import FONT_MEDIUM, FONT_TEXT, TWO_LINES, plain
from ...logos import ImageStore, Pixels, custom_logo, draw_logo
from ...sources import daily
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
GAP = 22
TOPICS = ["word", "quote", "flag", "history", "sports", "trivia", "language"]
ICONS = {"word": "books", "quote": "speech balloon", "history": "scroll", "sports": "trophy",
         "trivia": "red question mark", "language": "globe with meridians"}
COLORS = {"word": (120, 200, 255), "quote": (255, 210, 90), "flag": (255, 255, 255),
          "history": (230, 170, 110), "sports": (90, 230, 120), "trivia": (255, 120, 200),
          "language": (150, 160, 255)}
LANGUAGE_COLUMN = {"es": 1, "fr": 2, "de": 3, "it": 4, "pt": 5}


def _pick(items: list, today: date, salt: int = 0):
    """The same item all day, a different one each day."""
    return items[(today.toordinal() * 7 + salt) % len(items)]


class DailyScreen(Screen):
    refresh_interval = 3600.0

    def __init__(self, topics: list[str], language: str = "es", trivia_count: int = 1):
        self.topics = [t for t in TOPICS if t in topics] or ["word", "quote"]
        self.language = language if language in LANGUAGES else "es"
        self.trivia_count = max(1, min(3, int(trivia_count)))
        self.cards: list[tuple[str, str, str, str]] | None = None   # topic, label, headline, detail
        self.icons: dict[str, Pixels | None] = {}
        self.flags = ImageStore("logos/flags", 30, "flag")
        self.flag_key = ""
        self._day: date | None = None
        self._cache: dict[str, tuple[str, str, str]] = {}

    # -- data ---------------------------------------------------------------------------

    def update_data(self) -> None:
        today = date.today()
        if today != self._day:
            self._cache, self._day = {}, today
        failures = []
        for topic in self.topics:
            if topic in self._cache:
                continue
            try:
                self._cache[topic] = getattr(self, f"_{topic}")(today)
            except Exception as exc:          # one topic offline: the others still show
                failures.append(exc)
            if topic not in self.icons and topic in ICONS:
                self.icons[topic] = custom_logo(ICONS[topic])
        if failures and not self._cache:
            raise failures[0]
        self.cards = [(t, *self._cache[t]) for t in self.topics if t in self._cache]

    def _word(self, today: date):
        try:
            w = daily.word_of_the_day()
            word, part, meaning = w.word, w.part, w.meaning
        except Exception:
            word, part, meaning = _pick(WORDS, today)
        return "WORD OF THE DAY", f"{word.upper()}  {part}".strip(), meaning

    def _quote(self, today: date):
        quote, who = _pick(QUOTES, today, 3)
        return "QUOTE OF THE DAY", f"- {who.upper()}", f"\"{quote}\""

    def _flag(self, today: date):
        codes = daily.flag_codes()
        code = _pick(sorted(codes), today, 11)
        self.flags.ensure({code: [daily.flag_url(code)]})
        self.flag_key = code
        return "FLAG OF THE DAY", codes[code].upper(), ""

    def _history(self, today: date):
        moments = daily.on_this_day("selected", today)
        m = _pick(moments, today, 5)
        return f"ON THIS DAY  {today:%b} {today.day}, {m.year}".upper(), "", m.text

    def _sports(self, today: date):
        moments = daily.sports_moments(today)
        m = _pick(moments, today, 2)
        return f"TODAY IN SPORTS  {m.year}", "", m.text

    def _trivia(self, today: date):
        qs = daily.trivia(self.trivia_count)
        q = qs[0]
        choices = "   ".join(f"{'ABCD'[n]}) {c}" for n, c in enumerate(q.choices))
        return f"TRIVIA  {q.category.upper()}", q.question, f"{choices}          ANSWER: {q.answer}"

    def _language(self, today: date):
        phrase = _pick(PHRASES, today, 1)
        name = LANGUAGES[self.language]
        return f"{name.upper()} PHRASE", phrase[0], phrase[LANGUAGE_COLUMN[self.language]]

    # -- drawing ---------------------------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.cards is None:
            return self.draw_status(canvas, "DAILY LEARNING")
        x = 0
        for topic, label, headline, detail in self.cards:
            if x:
                x += GAP
            x = self._card(canvas, x, topic, label, headline, detail)
        return x

    def _card(self, canvas: Canvas, left: int, topic: str, label: str, headline: str, detail: str) -> int:
        x = left
        icon = self.flags.get(self.flag_key) if topic == "flag" else self.icons.get(topic)
        if icon:
            x += draw_logo(canvas, icon, x, 1) + 6
        color = COLORS[topic]
        top = canvas.draw_text(label + "  ", x, TWO_LINES[0], LABEL)
        if topic == "language":
            # English on top, the phrase underneath (accents kept: é, ñ, ü...)
            top += canvas.draw_text(headline, x + top, TWO_LINES[0], WHITE, FONT_MEDIUM)
            bottom = canvas.draw_text(detail, x, TWO_LINES[1], color, FONT_TEXT)
        elif topic == "flag":
            bottom = canvas.draw_text(headline, x, TWO_LINES[1], color)
        elif topic == "quote":
            top += canvas.draw_text(headline, x + top, TWO_LINES[0], color)
            bottom = canvas.draw_text(plain(detail), x, TWO_LINES[1], WHITE, FONT_MEDIUM)
        else:
            if headline:
                top += canvas.draw_text(plain(headline).upper() if topic == "word" else plain(headline),
                                        x + top, TWO_LINES[0], color, FONT_TEXT if topic == "word" else FONT_MEDIUM)
            bottom = canvas.draw_text(plain(detail), x, TWO_LINES[1], WHITE, FONT_MEDIUM)
        return x + max(top, bottom)

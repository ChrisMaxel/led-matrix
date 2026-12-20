"""Stock prices with company logos. Pick the tickers in config.toml under [stocks].

Each stock is a card:

    [logo]  AAPL
    [logo]  ▲ 0.43%
    [logo]  $355.58
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, THREE_LINES
from ...logos import LOGO_SIZE, ImageStore, Pixels, custom_logo, draw_logo
from ...sources import yahoo
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
UP: Color = (60, 220, 90)
DOWN: Color = (255, 70, 70)

CARD_GAP = 18        # between stocks
LOGO_GAP = 5         # between a logo and its text
ARROW_UP = ["...#...", "..###..", ".#####.", "#######"]
ARROW_DOWN = ARROW_UP[::-1]

# Friendly names for common symbols that aren't company tickers.
DEFAULT_NAMES = {"^GSPC": "S&P 500", "^DJI": "DOW", "^IXIC": "NASDAQ", "^RUT": "RUSSELL",
                 "^VIX": "VIX", "BTC-USD": "BTC", "ETH-USD": "ETH"}


def format_price(q: yahoo.Quote) -> str:
    p = q.price
    if p >= 10_000:
        text = f"{p:,.0f}"
    elif p >= 1:
        text = f"{p:,.2f}"
    else:
        text = f"{p:.4f}"
    if q.symbol.startswith("^"):  # an index is points, not dollars
        return text
    return ("$" if q.currency == "USD" else "") + text


def change_color(pct: float) -> Color:
    if round(pct, 2) > 0:
        return UP
    if round(pct, 2) < 0:
        return DOWN
    return LABEL


class StocksScreen(Screen):
    def __init__(self, tickers: list[str], names: dict[str, str] | None = None,
                 logos: dict[str, str] | None = None, refresh_minutes: float = 15):
        self.tickers = [t.strip().upper() for t in tickers if t.strip()]
        self.names = {**DEFAULT_NAMES, **{k.upper(): v for k, v in (names or {}).items()}}
        self.custom_logos = {k.upper(): v for k, v in (logos or {}).items()}
        self.refresh_interval = refresh_minutes * 60
        self.quotes: dict[str, yahoo.Quote] | None = None
        self.store = ImageStore("logos/stocks", LOGO_SIZE, "brand")
        self._logos: dict[str, Pixels | None] = {}

    # -- data --------------------------------------------------------------

    def update_data(self) -> None:
        quotes = dict(self.quotes or {})   # keep the last good price if one lookup fails
        errors = []
        for symbol in self.tickers:
            try:
                quotes[symbol] = yahoo.quote(symbol)
            except Exception as exc:
                errors.append(exc)
            self._load_logo(symbol)
        if errors and len(errors) == len(self.tickers):
            raise errors[0]
        self.quotes = quotes

    def _load_logo(self, symbol: str) -> None:
        """Your own image from [stocks.logos] first, else look the company up (once)."""
        if symbol in self._logos:
            return
        logo = custom_logo(self.custom_logos.get(symbol, ""), LOGO_SIZE, "brand")
        if logo is None:
            try:
                self.store.ensure({symbol.replace("^", "_"): [yahoo.logo_url(symbol)]})
                logo = self.store.get(symbol.replace("^", "_"))
            except Exception:
                logo = None  # no public logo (e.g. an index): show the text only
        self._logos[symbol] = logo

    # -- drawing -----------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.quotes is None:
            return self.draw_status(canvas, "STOCKS")
        x = 0
        for symbol in self.tickers:
            q = self.quotes.get(symbol)
            if q is None:
                continue
            if x:
                x += CARD_GAP
            x = self._draw_card(canvas, q, x)
        return x

    def _draw_card(self, canvas: Canvas, q: yahoo.Quote, left: int) -> int:
        x = left
        logo = self._logos.get(q.symbol)
        if logo:
            x += draw_logo(canvas, logo, x, 1) + LOGO_GAP

        font = FONT_MEDIUM
        w1 = canvas.draw_text(self.names.get(q.symbol, q.symbol), x, THREE_LINES[0], WHITE, font)

        # ▲ 0.43%   (arrow drawn as pixel art: the bold fonts have no triangles)
        color = change_color(q.change_pct)
        w2 = 0
        if color != LABEL:
            art = ARROW_UP if color == UP else ARROW_DOWN
            arrow_y = THREE_LINES[1] + font.cap_top + (font.cap_height - len(art)) // 2
            for dy, row in enumerate(art):
                for dx, ch in enumerate(row):
                    if ch == "#":
                        canvas.set_pixel(x + dx, arrow_y + dy, color)
            w2 = len(art[0]) + 3
        w2 += canvas.draw_text(f"{abs(q.change_pct):.2f}%", x + w2, THREE_LINES[1], color, font)

        w3 = canvas.draw_text(format_price(q), x, THREE_LINES[2], WHITE, font)
        return x + max(w1, w2, w3)

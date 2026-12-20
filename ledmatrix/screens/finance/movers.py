"""Today's top market movers: the biggest gainers, losers, most traded or largest US
stocks, as a run of cards with logos (Yahoo Finance, delayed up to 15 minutes).

    [icon] TOP      [logo] #1 NVDA        [logo] #2 PLTR
    [icon] GAINERS  [logo] ▲ 12.34%  ...
                    [logo] $145.20
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, FONT_TEXT, THREE_LINES, TWO_LINES
from ...logos import LOGO_SIZE, ImageStore, Pixels, custom_logo, draw_logo
from ...sources import yahoo
from ..base import Screen
from .stocks import ARROW_DOWN, ARROW_UP, CARD_GAP, DOWN, LABEL, LOGO_GAP, UP, WHITE, change_color

TITLES = {"gainers": ("TOP", "GAINERS", "chart increasing"), "losers": ("TOP", "LOSERS", "chart decreasing"),
          "active": ("MOST", "ACTIVE", "fire"), "market-cap": ("BIGGEST", "COMPANIES", "crown")}


def money(value: float) -> str:
    if value >= 10_000:
        return f"${value:,.0f}"
    if value >= 1:
        return f"${value:,.2f}"
    return f"${value:.4f}"


def big_money(value: float) -> str:
    """3.21e12 -> '$3.21T'."""
    for limit, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if value >= limit:
            return f"${value / limit:.2f}{unit}"
    return f"${value:,.0f}"


def draw_change(canvas: Canvas, pct: float, x: int, y: int, font=FONT_MEDIUM) -> int:
    """▲ 1.23% in green (▼ in red), the arrow drawn as pixel art. Returns its width."""
    color = change_color(pct)
    w = 0
    if color != LABEL:
        art = ARROW_UP if color == UP else ARROW_DOWN
        top = y + font.cap_top + (font.cap_height - len(art)) // 2
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch == "#":
                    canvas.set_pixel(x + dx, top + dy, color)
        w = len(art[0]) + 3
    return w + canvas.draw_text(f"{abs(pct):.2f}%", x + w, y, color, font)


class MoversScreen(Screen):
    def __init__(self, kind: str = "gainers", count: int = 16, refresh_minutes: float = 15):
        self.kind = kind if kind in TITLES else "gainers"
        self.count = max(1, min(30, int(count)))
        self.refresh_interval = refresh_minutes * 60
        self.movers: list[yahoo.Mover] | None = None
        self.store = ImageStore("logos/stocks", LOGO_SIZE, "brand")
        self._logos: dict[str, Pixels | None] = {}
        self.icon: Pixels | None = None

    def update_data(self) -> None:
        movers = yahoo.movers(self.kind, self.count)
        for m in movers:
            if m.symbol not in self._logos:
                try:
                    self.store.ensure({m.symbol: [yahoo.logo_url(m.symbol)]})
                    self._logos[m.symbol] = self.store.get(m.symbol)
                except Exception:
                    self._logos[m.symbol] = None       # no logo: the card is text only
        if self.icon is None:
            self.icon = custom_logo(TITLES[self.kind][2])
        self.movers = movers

    def draw(self, canvas: Canvas) -> int:
        if self.movers is None:
            return self.draw_status(canvas, " ".join(TITLES[self.kind][:2]))
        top, bottom, _ = TITLES[self.kind]
        x = 0
        if self.icon:
            x = draw_logo(canvas, self.icon, 0, 1) + LOGO_GAP
        x += max(canvas.draw_text(top, x, TWO_LINES[0], LABEL, FONT_TEXT),
                 canvas.draw_text(bottom, x, TWO_LINES[1], WHITE, FONT_TEXT))
        for rank, m in enumerate(self.movers, 1):
            x = self._card(canvas, m, rank, x + CARD_GAP)
        return x

    def _card(self, canvas: Canvas, m: yahoo.Mover, rank: int, left: int) -> int:
        x = left
        logo = self._logos.get(m.symbol)
        if logo:
            x += draw_logo(canvas, logo, x, 1) + LOGO_GAP
        font = FONT_MEDIUM
        r = canvas.draw_text(f"{rank} ", x, THREE_LINES[0], LABEL, font)
        w1 = r + canvas.draw_text(m.symbol, x + r, THREE_LINES[0], WHITE, font)
        w2 = draw_change(canvas, m.change_pct, x, THREE_LINES[1])
        third = big_money(m.market_cap) if self.kind == "market-cap" and m.market_cap else money(m.price)
        w3 = canvas.draw_text(third, x, THREE_LINES[2], WHITE, font)
        return x + max(w1, w2, w3)

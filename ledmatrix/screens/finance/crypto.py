"""Cryptocurrencies with their logos, the price, the change over 24 hours and a little
chart of the last 7 days (CoinGecko, no key). Either the top few by market value, or
the coins you pick.

    [logo] BTC        /\\/~\\
    [logo] ▲ 2.31%   7-day chart
    [logo] $46,865
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, THREE_LINES
from ...logos import LOGO_SIZE, ImageStore, Pixels, draw_logo
from ...sources import crypto
from ..base import Screen
from .movers import draw_change, money
from .stocks import CARD_GAP, DOWN, LOGO_GAP, UP, WHITE

CHART_W, CHART_H, CHART_Y = 36, 18, 7


class CryptoScreen(Screen):
    def __init__(self, top: int = 3, coins: list[str] | None = None, chart: bool = True,
                 refresh_minutes: float = 5):
        self.top = max(1, min(25, int(top)))
        self.symbols = [c.strip().upper() for c in (coins or []) if c.strip()]
        self.chart = chart
        self.refresh_interval = max(2.0, refresh_minutes) * 60
        self.coins: list[crypto.Coin] | None = None
        self.store = ImageStore("logos/crypto", LOGO_SIZE, "logo")

    def update_data(self) -> None:
        coins = crypto.coins(self.top, self.symbols or None)
        for c in coins:
            if c.image_url:
                try:
                    self.store.ensure({c.id: [c.image_url]})
                except Exception:
                    pass                                # no logo: text only
        self.coins = coins

    def draw(self, canvas: Canvas) -> int:
        if self.coins is None:
            return self.draw_status(canvas, "CRYPTO")
        x = 0
        for coin in self.coins:
            if x:
                x += CARD_GAP
            x = self._card(canvas, coin, x)
        return x

    def _card(self, canvas: Canvas, c: crypto.Coin, left: int) -> int:
        x = left
        logo: Pixels | None = self.store.get(c.id)
        if logo:
            x += draw_logo(canvas, logo, x, 1) + LOGO_GAP
        w = max(canvas.draw_text(c.symbol, x, THREE_LINES[0], WHITE, FONT_MEDIUM),
                draw_change(canvas, c.change_pct, x, THREE_LINES[1]),
                canvas.draw_text(money(c.price), x, THREE_LINES[2], WHITE, FONT_MEDIUM))
        x += w
        if self.chart and len(c.week) > 2:
            x += 6
            self._chart(canvas, c.week, x, UP if c.week[-1] >= c.week[0] else DOWN)
            x += CHART_W
        return x

    @staticmethod
    def _chart(canvas: Canvas, prices: list[float], x0: int, color: Color) -> None:
        """The last 7 days as a line, scaled to its own high and low, with a faint fill."""
        low, high = min(prices), max(prices)
        span = (high - low) or 1.0
        n = len(prices)
        fill = tuple(c // 5 for c in color)
        prev = None
        for i in range(CHART_W):
            p = prices[min(n - 1, round(i * (n - 1) / (CHART_W - 1)))]
            y = CHART_Y + CHART_H - 1 - round((p - low) / span * (CHART_H - 1))
            for yy in range(y + 1, CHART_Y + CHART_H):
                canvas.set_pixel(x0 + i, yy, fill)                   # type: ignore[arg-type]
            if prev is not None:                                      # join steep steps
                for yy in range(min(prev, y), max(prev, y) + 1):
                    canvas.set_pixel(x0 + i, yy, color)
            canvas.set_pixel(x0 + i, y, color)
            prev = y

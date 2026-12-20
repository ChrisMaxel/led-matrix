"""Top Steam games on sale, styled like Steam's own price tags.

    [icon]  BALDUR'S GATE 3
    [icon]  OVERWHELMINGLY POSITIVE 96%
    [icon]  [-30%][ $59.99  $41.99 ]     <- green tag, gray struck-through price
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...drawn_logos import steam as steam_logo
from ...fonts import FONT_MEDIUM, FONT_TEXT, TWO_LINES, plain
from ...logos import ImageStore, Pixels, draw_logo
from ...sources import steam
from ..base import Screen

# Steam store colors.
STEAM_BLUE: Color = (102, 192, 244)     # #66c0f4: positive reviews, links
MIXED: Color = (185, 160, 116)          # #b9a074
NEGATIVE: Color = (230, 110, 60)        # #a34c25, brightened for LEDs
PCT_BG: Color = (76, 107, 34)           # #4c6b22: discount tag
PCT_TEXT: Color = (190, 238, 17)        # #beee11
PRICE_BG: Color = (34, 46, 56)          # #344654, darkened: LEDs make it look brighter
OLD_PRICE: Color = (150, 170, 182)      # #738895, lifted so it reads on LEDs
STRIKE: Color = (95, 112, 124)          # the line through the old price
NEW_PRICE: Color = (255, 255, 255)
WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)

ICON = 32                               # Steam's game icons are 32x32: full height
FONT = FONT_MEDIUM
NAME_Y = FONT.top_for(0, 9)             # capitals rows 0-8
REVIEW_Y = FONT.top_for(10, 9)          # rows 10-18
TAG_TOP, TAG_H = 20, 12                 # price tags, rows 20-31
TAG_TEXT_Y = FONT.top_for(TAG_TOP, TAG_H)
DEAL_GAP = 18


def money(cents: int, currency: str) -> str:
    amount = f"{cents / 100:,.2f}"
    return {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "$", "AUD": "$"}.get(currency, "") + amount


def review_color(score: int) -> Color:
    if score >= 6:
        return STEAM_BLUE
    if score == 5:
        return MIXED
    return NEGATIVE


class SteamSalesScreen(Screen):
    refresh_interval = 3600.0   # sales change daily at most

    def __init__(self, count: int = 3, country: str = "us"):
        self.count = count
        self.country = country
        self.deals: list[steam.Deal] | None = None
        self.icons = ImageStore("art/steam", ICON, "photo")

    def update_data(self) -> None:
        deals = steam.top_specials(self.count, self.country)
        for d in deals:
            url = d.icon_url or d.header_url
            if url:
                try:
                    self.icons.ensure({str(d.appid): [url]})
                except Exception:
                    pass
        self.deals = deals

    # -- drawing -----------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.deals is None:
            return self.draw_status(canvas, "STEAM SALES")
        if not self.deals:
            return 0
        x = draw_logo(canvas, steam_logo(), 0, 1) + 6
        x += max(canvas.draw_text("STEAM", x, TWO_LINES[0], WHITE, FONT_TEXT),
                 canvas.draw_text("SPECIALS", x, TWO_LINES[1], STEAM_BLUE, FONT_TEXT))
        for deal in self.deals:
            x = self._draw_deal(canvas, deal, x + DEAL_GAP)
        return x

    def _draw_deal(self, canvas: Canvas, deal: steam.Deal, left: int) -> int:
        x = left
        icon: Pixels | None = self.icons.get(str(deal.appid))
        if icon:
            x += draw_logo(canvas, icon, x, 0) + 5

        w1 = canvas.draw_text(plain(deal.name).upper(), x, NAME_Y, WHITE, FONT)
        w2 = 0
        if deal.review_label:
            color = review_color(deal.review_score)
            w2 = canvas.draw_text(deal.review_label.upper(), x, REVIEW_Y, color, FONT)
            w2 += canvas.draw_text(f" {deal.review_pct}%", x + w2, REVIEW_Y, LABEL, FONT)
        return x + max(w1, w2, self._draw_price_tag(canvas, deal, x))

    @staticmethod
    def _draw_price_tag(canvas: Canvas, deal: steam.Deal, x: int) -> int:
        """[-30%][ $39.99 $27.99 ] in Steam's colors; returns the width."""
        pct = f"-{deal.discount_pct}%"
        old, new = money(deal.original, deal.currency), money(deal.final, deal.currency)

        pct_w = FONT.text_width(pct) + 6
        canvas.fill_rect(x, TAG_TOP, pct_w, TAG_H, PCT_BG)
        canvas.draw_text(pct, x + 3, TAG_TEXT_Y, PCT_TEXT, FONT)

        px = x + pct_w
        old_w, new_w = FONT.text_width(old), FONT.text_width(new)
        box_w = 4 + old_w + 5 + new_w + 4
        canvas.fill_rect(px, TAG_TOP, box_w, TAG_H, PRICE_BG)
        # Strike line first and dimmer, so the digits drawn over it stay readable.
        strike_y = TAG_TEXT_Y + FONT.cap_top + FONT.cap_height // 2
        canvas.fill_rect(px + 3, strike_y, old_w + 2, 1, STRIKE)
        canvas.draw_text(old, px + 4, TAG_TEXT_Y, OLD_PRICE, FONT)
        canvas.draw_text(new, px + 4 + old_w + 5, TAG_TEXT_Y, NEW_PRICE, FONT)
        return pct_w + box_w

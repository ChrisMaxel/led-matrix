"""Live weather radar: the last hour or so of rain and snow looping over a dark map of
your area, with your spot blinking in the middle, and a note on whether anything's
falling nearby.

    [ map with radar moving across it .......... (*) ............ ]  RADAR  GREEN BAY
    [                                                              ]  3:40 PM
    [                                                              ]  RAIN NEARBY
"""

from __future__ import annotations

import math
import time
from datetime import datetime

from PIL import Image, ImageDraw

from ...canvas import Frame
from ...fonts import FONT_3X5, FONT_5X7
from ...sources import radar
from ..base import AnimatedScreen
from ..fun.sprites import text

AREAS = {"close": 7, "region": 6, "wide": 5}       # map zoom for each choice
SCALE = 2                                          # map pixels per LED (sharper than 1:1)
NEARBY = 7                                         # LEDs around home that count as "nearby"
STEP, LAST_HOLD = 0.45, 1.8                        # seconds per radar picture; the newest stays longer
PANEL_W = 96                                       # room for the words on the right


def _land(img: Image.Image) -> Image.Image:
    """CARTO's dark map, made to show on LEDs: water deep blue, land dim, borders gray."""
    gray = img.convert("L")
    lut_r, lut_g, lut_b = [], [], []
    for v in range(256):
        if v < 30:
            c = (0, 6, 26)                         # water
        elif v < 60:
            c = (12, 16, 12)                       # land
        else:
            k = min(1.0, (v - 60) / 120)
            c = (round(25 + 50 * k), round(28 + 50 * k), round(30 + 50 * k))   # borders, roads
        lut_r.append(c[0])
        lut_g.append(c[1])
        lut_b.append(c[2])
    return Image.merge("RGB", (gray.point(lut_r), gray.point(lut_g), gray.point(lut_b)))


def _strengthen(layer: Image.Image) -> Image.Image:
    """Radar colors made bolder for LEDs; faint speckle dropped."""
    r, g, b, a = layer.split()
    a = a.point(lambda v: 0 if v < 28 else min(255, v * 2))
    return Image.merge("RGBA", (r, g, b, a))


class RadarScreen(AnimatedScreen):
    fps = 20.0
    hold = 12.0
    refresh_interval = 300.0

    def __init__(self, lat: float, lon: float, place: str = "", area: str = "region", frames: int = 8):
        super().__init__()
        self.lat, self.lon = lat, lon
        self.place = place.upper()[:14]
        self.zoom = AREAS.get(area, 6)
        self.count = max(2, min(13, int(frames)))
        self.frames: list[tuple[int, Image.Image, str]] = []   # (time, picture, what's nearby)
        self._layers: dict[str, Image.Image] = {}
        self._base: Image.Image | None = None
        self._panels: dict[int, Image.Image] = {}
        self.t = 0.0

    def _map_width(self) -> int:
        w = self.panel_width
        return w if w <= 128 else w - PANEL_W

    # -- data ---------------------------------------------------------------------------

    def update_data(self) -> None:
        mw = self._map_width()
        area = radar.Area(self.lat, self.lon, self.zoom, mw * SCALE, 32 * SCALE)
        if self._base is None or self._base.width != mw:
            self._base = _land(radar.base_map(area).resize((mw, 32), Image.LANCZOS))
            self._layers = {}
        host, frames = radar.frame_list()
        frames = frames[-self.count:]
        layers = {}
        for when, path in frames:
            layer = self._layers.get(path)
            if layer is None:
                layer = _strengthen(radar.radar_layer(area, host, path).resize((mw, 32), Image.BOX))
            layers[path] = layer
        self._layers = layers
        out = []
        for when, path in frames:
            pic = self._base.convert("RGBA")
            pic.alpha_composite(layers[path])
            out.append((when, pic.convert("RGB"), self._nearby(layers[path])))
        self.frames = out
        self._panels = {}

    def _nearby(self, layer: Image.Image) -> str:
        """'SNOW NEARBY', 'RAIN NEARBY' or 'DRY NEARBY', from the pixels around home."""
        cx, cy = layer.width // 2, 16
        px = layer.load()
        rain = snow = 0
        for y in range(max(0, cy - NEARBY), min(32, cy + NEARBY + 1)):
            for x in range(max(0, cx - NEARBY), min(layer.width, cx + NEARBY + 1)):
                r, g, b, a = px[x, y]
                if a < 90:
                    continue
                if b > r + 20:                         # RainViewer: rain in blues and greens,
                    rain += 1                          # snow in whites and sandy tones
                else:
                    snow += 1
        if rain + snow < 8:
            return "DRY NEARBY"
        return "SNOW NEARBY" if snow > rain else "RAIN NEARBY"

    # -- every frame ----------------------------------------------------------------------

    def start(self) -> None:
        self.t = 0.0

    def render(self, dt: float) -> Frame:
        self.t += dt
        w = self.panel_width
        img = Image.new("RGB", (w, 32))
        if not self.frames:
            d = ImageDraw.Draw(img)
            msg = "RADAR UNAVAILABLE" if self.last_error else "LOADING RADAR..."
            text(d, msg, 4, 12, (255, 80, 80) if self.last_error else (220, 220, 220), FONT_5X7)
            return Frame(w, 32, img.tobytes())
        n = len(self.frames)
        cycle = STEP * (n - 1) + LAST_HOLD
        k = self.t % cycle
        i = min(n - 1, int(k / STEP))
        when, pic, nearby = self.frames[i]
        img.paste(pic, (0, 0))
        d = ImageDraw.Draw(img)
        mw = pic.width
        if int(self.t * 3) % 2 == 0:                           # home, blinking
            d.rectangle([mw // 2 - 1, 15, mw // 2, 16], fill=(255, 40, 40))
        # progress dots along the bottom: which picture this is
        for j in range(n):
            d.point((mw - 2 - (n - 1 - j) * 2, 31), fill=(255, 255, 255) if j == i else (60, 60, 70))
        if w > 128:
            if i not in self._panels:
                self._panels[i] = self._panel(when, nearby, i == n - 1)
            img.paste(self._panels[i], (mw, 0))
        return Frame(w, 32, img.tobytes())

    def _panel(self, when: int, nearby: str, newest: bool) -> Image.Image:
        img = Image.new("RGB", (PANEL_W, 32))
        d = ImageDraw.Draw(img)
        text(d, "RADAR", 5, 2, (0, 200, 255), FONT_5X7)
        if self.place:
            text(d, self.place, 5 + FONT_5X7.text_width("RADAR") + 4, 4, (150, 150, 160), FONT_3X5)
        local = datetime.fromtimestamp(when)
        clock = f"{local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}"
        text(d, clock, 5, 12, (235, 235, 235) if newest else (130, 130, 140), FONT_5X7)   # newest: brighter
        color = {"DRY NEARBY": (60, 220, 90), "RAIN NEARBY": (80, 170, 255),
                 "SNOW NEARBY": (235, 235, 255)}[nearby]
        text(d, nearby, 5, 22, color, FONT_5X7)
        return img

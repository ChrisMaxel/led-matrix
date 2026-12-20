"""Live drive time for one route, with a mini map colored by traffic.

Each route in config.toml becomes its own TrafficScreen. Without a TomTom API
key the screen runs a simulation (marked "SIM") so you can see how it looks.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace
from datetime import datetime

from ...canvas import Canvas, Color
from ...colors import hex_color
from ...fonts import FONT_3X5, FONT_BIG, FONT_MEDIUM, THREE_LINES
from ...icons import ICON_SIZE, MONO_ICONS, draw_mono_icon
from ...logos import custom_logo, draw_logo
from ...sources import tomtom
from ...sources.tomtom import CONGESTED, FREE, JAMMED, SLOW, Route
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
MAP_FRAME: Color = (35, 35, 45)
SIM_TAG: Color = (255, 110, 110)

LEVEL_COLORS: dict[int, Color] = {
    FREE: (40, 200, 80),        # green
    SLOW: (255, 200, 0),        # yellow
    CONGESTED: (255, 120, 0),   # orange
    JAMMED: (255, 40, 40),      # red
}

# Overall status: label, color. Thresholds are in status_for().
CLEAR = ("CLEAR", LEVEL_COLORS[FREE])
LIGHT = ("LIGHT", LEVEL_COLORS[SLOW])
HEAVY = ("HEAVY", LEVEL_COLORS[JAMMED])

# Layout (two 16-pixel lines).
FONT = FONT_MEDIUM
LINE_Y = THREE_LINES     # three lines of text
MAP_SIZE = 30            # mini map, rows 1-30
LOGO = 30                # route logo at the start of the screen, rows 1-30
BAR_Y = LINE_Y[1] + FONT.cap_top     # traffic bar, level with the middle line's capitals
BAR_H = FONT.cap_height
BAR_MIN_W = 20                       # the bar stretches to match the title's width
BIG_TOP_Y = FONT_BIG.top_for(0, FONT_BIG.cap_height)  # big minutes in rows 0-18, "MIN" below


def status_for(route: Route) -> tuple[str, Color]:
    """Google-Maps-style summary: green / yellow / red."""
    ratio = route.travel_s / max(1, route.free_flow_s)
    delay_min = route.delay_s / 60
    if ratio >= 1.4 or delay_min >= 15:
        return HEAVY
    if ratio >= 1.12 or delay_min >= 4:
        return LIGHT
    return CLEAR


def _dim(color: Color, k: float) -> Color:
    return tuple(round(c * k) for c in color)  # type: ignore[return-value]


def _line(canvas: Canvas, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
    """Bresenham line."""
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        canvas.set_pixel(x0, y0, color)
        if x0 == x1 and y0 == y1:
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


class TrafficSimulator:
    """Believable fake traffic for previewing the screen without an API key."""

    def __init__(self, seed: str):
        self.rng = random.Random(seed)
        self.miles = self.rng.uniform(8, 18)
        self.free_flow_s = int(self.miles * 1.6 * 60)
        self.factor = self.rng.uniform(1.0, 1.6)
        # A wiggly path from the bottom-left to the top-right of the map.
        waypoints = [(0.0, 0.0)]
        for i in range(1, 5):
            t = i / 5
            waypoints.append((t + self.rng.uniform(-0.12, 0.12), t + self.rng.uniform(-0.12, 0.12)))
        waypoints.append((1.0, 1.0))
        self.points = []
        for (x0, y0), (x1, y1) in zip(waypoints, waypoints[1:]):
            for k in range(10):
                t = k / 10
                self.points.append((33.9 + (y0 + (y1 - y0) * t) * 0.1, -84.5 + (x0 + (x1 - x0) * t) * 0.12))
        self.points.append((34.0, -84.38))

    def step(self) -> Route:
        self.factor = min(1.9, max(1.0, self.factor + self.rng.uniform(-0.15, 0.15)))
        n = len(self.points) - 1
        levels = [FREE] * n
        jams = round((self.factor - 1.0) * 5)  # more slow stretches when traffic is worse
        for _ in range(jams):
            start = self.rng.randrange(n)
            length = self.rng.randint(3, 10)
            level = self.rng.choice([SLOW, SLOW, CONGESTED, JAMMED] if self.factor > 1.3 else [SLOW, SLOW, CONGESTED])
            for i in range(start, min(n, start + length)):
                levels[i] = max(levels[i], level)
        travel = int(self.free_flow_s * self.factor)
        return Route(self.points, levels, self.miles * 1609.34, travel, self.free_flow_s,
                     travel - self.free_flow_s)


class TrafficScreen(Screen):
    def __init__(self, route: dict, api_key: str = "", refresh_minutes: float = 5):
        self.name = route.get("name", "ROUTE")
        self.origin = route.get("from", "")
        self.destination = route.get("to", "")
        # What the panel calls this trip. Older configs used name + to_label.
        self.title = route.get("title") or f"{self.name} {route.get('to_label', '')}".strip()
        self.color = hex_color(route.get("color"), WHITE)
        self.icon = route.get("icon", "car")
        self.api_key = api_key
        self.simulated = not api_key
        self.refresh_interval = 30.0 if self.simulated else refresh_minutes * 60
        self.route: Route | None = None
        self.updated: datetime | None = None
        self._icon_pixels = None
        self._coords = None
        self._map_cache = None    # projected route points, per route
        self._dist_cache = None   # distance along the route, per route
        self._sim = TrafficSimulator(self.name) if self.simulated else None

    # -- data --------------------------------------------------------------

    def update_data(self) -> None:
        self._load_custom_icon()
        if self._sim:
            self.route = self._sim.step()
        else:
            if self._coords is None:
                self._coords = (tomtom.geocode(self.origin, self.api_key),
                                tomtom.geocode(self.destination, self.api_key))
            self.route = tomtom.route(*self._coords, self.api_key)
        self.updated = datetime.now()

    def _load_custom_icon(self) -> None:
        """icon = a PNG name, an emoji word or site:company.com -> 30x30 logo, once."""
        if self._icon_pixels is None and self.icon not in MONO_ICONS:
            self._icon_pixels = custom_logo(self.icon, LOGO)

    # -- drawing -----------------------------------------------------------
    #
    #  [logo]  [map ]  WORK              2 3      (drive time, colored green /
    #  [logo]  [map ]  [=bar=] 11 MI    (big)      yellow / red by traffic)
    #  [logo]  [map ]  +4 MIN                MIN

    def draw(self, canvas: Canvas) -> int:
        route = self.route
        if route is None:
            return self.draw_status(canvas, f"{self.name.upper()} TRAFFIC")

        # TomTom only pinpoints incidents and jams, so tint the whole route by its
        # overall status and draw any reported jams on top at their real location.
        base = {CLEAR[0]: FREE, LIGHT[0]: SLOW, HEAVY[0]: CONGESTED}[status_for(route)[0]]
        route = replace(route, levels=[max(level, base) for level in route.levels])

        # Intro: the route's logo (or built-in icon at double size), full height.
        x = 0
        if self._icon_pixels:
            x = draw_logo(canvas, self._icon_pixels, 0, 1) + 6
        elif draw_mono_icon(canvas, self.icon, 3, 4, self.color, scale=2):
            x = ICON_SIZE * 2 + 6 + 6

        self._draw_map(canvas, route, x, 1)
        if self.simulated:
            canvas.draw_text("SIM", x + 2, 2, SIM_TAG, FONT_3X5)

        # Title, then the traffic bar + distance (as wide as the title), then the delay.
        _, color = status_for(route)
        x += MAP_SIZE + 5
        w1 = canvas.draw_text(self.title.upper(), x, LINE_Y[0], self.color, FONT)

        miles = route.length_m / 1609.34
        dist = f"{miles:.0f} MI" if miles >= 10 else f"{miles:.1f} MI"
        bar_w = max(BAR_MIN_W, w1 - FONT.text_width(dist) - 4)
        self._draw_bar(canvas, route, x, BAR_Y, bar_w)
        w2 = bar_w + 4 + canvas.draw_text(dist, x + bar_w + 4, LINE_Y[1], LABEL, FONT)

        delay_min = round(route.delay_s / 60)
        delay = f"+{delay_min} MIN" if delay_min >= 1 else "NO DELAY"
        w3 = canvas.draw_text(delay, x, LINE_Y[2], color, FONT)
        x += max(w1, w2, w3) + 8

        # Big drive time at the top, colored by traffic, with "MIN" centered under it.
        minutes = str(round(route.travel_s / 60))
        w = max(FONT_BIG.text_width(minutes), FONT.text_width("MIN"))
        canvas.draw_text(minutes, x + (w - FONT_BIG.text_width(minutes)) // 2, BIG_TOP_Y, color, FONT_BIG)
        canvas.draw_text("MIN", x + (w - FONT.text_width("MIN")) // 2, LINE_Y[2], LABEL, FONT)
        return x + w

    def _draw_map(self, canvas: Canvas, route: Route, x0: int, y0: int) -> None:
        """The route's real shape, squeezed into a small box, colored by traffic."""
        size = MAP_SIZE
        for i in range(size):  # thin frame
            for px, py in ((x0 + i, y0), (x0 + i, y0 + size - 1), (x0, y0 + i), (x0 + size - 1, y0 + i)):
                canvas.set_pixel(px, py, MAP_FRAME)
        if len(route.points) < 2:
            return

        # Real routes have hundreds of points but the map is ~24 pixels across:
        # project once per route, keeping only points that land on a new pixel.
        key = (id(route.points), x0, y0)
        if self._map_cache is None or self._map_cache[0] != key:
            self._map_cache = (key, self._project(route.points, x0, y0, size))
        pts = self._map_cache[1]  # [(x, y, index into route.points)]

        # Green first, then worse traffic on top so slowdowns are never hidden.
        for level in (FREE, SLOW, CONGESTED, JAMMED):
            for (ax, ay, i), (bx, by, j) in zip(pts, pts[1:]):
                seg_level = max(route.levels[i:j] or [FREE])
                if seg_level == level:
                    _line(canvas, ax, ay, bx, by, LEVEL_COLORS[level])
        sx, sy, _ = pts[0]
        ex, ey, _ = pts[-1]
        canvas.fill_rect(ex - 1, ey - 1, 3, 3, WHITE)        # destination
        canvas.fill_rect(sx - 1, sy - 1, 3, 3, self.color)   # home (start), in the route's color

    @staticmethod
    def _project(points: list[tuple[float, float]], x0: int, y0: int, size: int) -> list[tuple[int, int, int]]:
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        k = math.cos(math.radians(sum(lats) / len(lats)))  # longitude shrink at this latitude
        min_lon, max_lat = min(lons), max(lats)
        span_x = (max(lons) - min_lon) * k or 1e-9
        span_y = (max_lat - min(lats)) or 1e-9
        inner = size - 6
        scale = inner / max(span_x, span_y)
        off_x = x0 + 3 + (inner - span_x * scale) / 2
        off_y = y0 + 3 + (inner - span_y * scale) / 2
        out: list[tuple[int, int, int]] = []
        for i, (lat, lon) in enumerate(points):
            p = (round(off_x + (lon - min_lon) * k * scale), round(off_y + (max_lat - lat) * scale), i)
            if not out or p[:2] != out[-1][:2] or i == len(points) - 1:
                out.append(p)
        return out

    def _draw_bar(self, canvas: Canvas, route: Route, x0: int, y0: int, width: int) -> None:
        """The route stretched into a straight bar (start on the left), colored by traffic."""
        # Cumulative distance along the route, so the bar is proportional to miles
        # (computed once per route).
        if self._dist_cache is None or self._dist_cache[0] != id(route.points):
            dist = [0.0]
            for (la0, lo0), (la1, lo1) in zip(route.points, route.points[1:]):
                k = math.cos(math.radians(la0))
                dist.append(dist[-1] + math.hypot(la1 - la0, (lo1 - lo0) * k))
            self._dist_cache = (id(route.points), dist)
        dist = self._dist_cache[1]
        total = dist[-1] or 1.0
        seg = 0
        for col in range(width):
            target = (col + 0.5) / width * total
            while seg < len(route.levels) - 1 and dist[seg + 1] < target:
                seg += 1
            level = route.levels[seg] if route.levels else FREE
            canvas.fill_rect(x0 + col, y0, 1, BAR_H, _dim(LEVEL_COLORS[level], 0.75))
            if col % 4 < 2:  # dashed lane line down the middle
                canvas.fill_rect(x0 + col, y0 + BAR_H // 2, 1, 1, WHITE)

"""Device status: is everything working? Handy during setup.

    [ok]  STATUS     WEB PAGE                 INTERNET   CPU        MEMORY   DISK   UPTIME   DATA
    [ok]  ALL GOOD   http://192.168.1.50:8080 OK         48°C 12%   35%      40%    3D 4H    14 OK
                                                                                   TRAFFIC: TIMEOUT ...
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...drawn_logos import status as status_icon
from ...fonts import TWO_LINES
from ...logos import draw_logo
from ... import health
from ..base import Screen

LABEL: Color = (150, 150, 150)
GOOD: Color = (60, 220, 90)
WARN: Color = (255, 200, 0)
BAD: Color = (255, 70, 70)
WHITE: Color = (235, 235, 235)
GAP = 16


def level(value: float | None, warn: float, bad: float) -> Color:
    if value is None:
        return LABEL
    return BAD if value >= bad else WARN if value >= warn else GOOD


class StatusScreen(Screen):
    refresh_interval = 15.0

    def __init__(self):
        self.info: dict | None = None
        self.web_url = ""     # filled in by the controller when the web page is running

    def update_data(self) -> None:
        self.info = health.snapshot(getattr(self, "app", None), self.web_url)

    def draw(self, canvas: Canvas) -> int:
        info = self.info
        if info is None:
            return self.draw_status(canvas, "STATUS")
        x = draw_logo(canvas, status_icon(info["ok"]), 0, 1) + 6

        def block(label: str, value: str, color: Color) -> None:
            nonlocal x
            x += max(canvas.draw_text(label, x, TWO_LINES[0], LABEL),
                     canvas.draw_text(value, x, TWO_LINES[1], color)) + GAP

        failing = info["failing"]
        block("STATUS", "ALL GOOD" if info["ok"] else f"{len(failing)} PROBLEM" + ("S" if len(failing) != 1 else ""),
              GOOD if info["ok"] else BAD)
        block("WEB PAGE", info["web_url"] or "OFF", WHITE if info["web_url"] else LABEL)
        block("INTERNET", "OK" if info["internet"] else "DOWN", GOOD if info["internet"] else BAD)
        cpu = []
        if info["cpu_temp"] is not None:
            cpu.append(f"{info['cpu_temp']:.0f}°C")
        if info["cpu_load"] is not None:
            cpu.append(f"{info['cpu_load']:.0f}%")
        block("CPU", " ".join(cpu) or "?", level(info["cpu_temp"], 65, 75))
        if info["memory"] is not None:
            block("MEMORY", f"{info['memory']:.0f}%", level(info["memory"], 75, 90))
        block("DISK", f"{info['disk']:.0f}%", level(info["disk"], 80, 92))
        block("UPTIME", info["system_uptime"] if info["system_uptime"] != "?" else info["app_uptime"], WHITE)
        block("FPS", f"{info['fps']:.0f}", WHITE)
        ok = sum(1 for r in info["screens"] if r["ok"])
        block("DATA", f"{ok} OK", GOOD if not failing else WARN)
        for r in failing:  # what's broken, e.g. "TRAFFIC:WORK" over "TIMED OUT"
            message = r["error"].split(": ", 1)[-1]
            block(r["screen"].rpartition("/")[2].upper(), message[:32].upper(), BAD)
        return x - GAP

"""Bambu Lab 3D printer status. Shows while printing; hidden when the printer is idle.

    [printer]  A1  PRINTING                       64%
    [ icon  ]  TEGAN CAT
    [       ]  ETA 11:42 PM  PLA [color]  LAYER 45/120
               [==================|--------------]
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from ...canvas import Canvas, Color
from ...colors import vivid
from ...drawn_logos import printer as printer_icon
from ...fonts import CENTER_Y, FONT_5X7, FONT_MEDIUM, plain
from ...logos import draw_logo
from ...sources import bambu
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
TRACK: Color = (45, 45, 50)
STATES: dict[str, tuple[str, Color]] = {
    "PREPARE": ("PREPARING", (0, 170, 200)),
    "RUNNING": ("PRINTING", (0, 200, 230)),
    "PAUSE": ("PAUSED", (255, 200, 0)),
    "FINISH": ("FINISHED", (60, 220, 90)),
    "FAILED": ("FAILED", (255, 70, 70)),
}

FONT = FONT_MEDIUM
LINE1_Y = FONT.top_for(0, 9)        # capitals rows 0-8
LINE2_Y = FONT.top_for(10, 9)       # rows 10-18
LINE3_Y = 20                        # 5x7 text, rows 20-26
BAR_Y, BAR_H = 28, 4                # rows 28-31
MIN_W = 120
MAX_JOB = 28


def clock_label(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


class PrinterScreen(Screen):
    refresh_interval = 5.0

    def __init__(self, host: str, serial: str, access_code: str, name: str = "A1",
                 show_finished_minutes: float = 30):
        self.name = name
        self.configured = bool(host and serial and access_code)
        self.printer = bambu.BambuPrinter(host, serial, access_code) if self.configured else None
        self.show_finished = show_finished_minutes * 60
        self.status: bambu.PrintStatus | None = None
        self._last_state = ""
        self._finished_at: float | None = None

    def update_data(self) -> None:
        if not self.printer or not bambu.available():
            return
        self.printer.poll()
        status = self.printer.status()
        if status:
            # Remember when a print ends, to show FINISHED / FAILED for a while.
            if status.state in ("FINISH", "FAILED") and self._last_state not in ("", "FINISH", "FAILED"):
                self._finished_at = time.monotonic()
            self._last_state = status.state
        self.status = status

    def _visible(self, s: bambu.PrintStatus) -> bool:
        if s.state in ("PREPARE", "RUNNING", "PAUSE"):
            return True
        if s.state in ("FINISH", "FAILED") and self._finished_at is not None:
            return time.monotonic() - self._finished_at < self.show_finished
        return False

    def draw(self, canvas: Canvas) -> int:
        if not self.configured:
            return canvas.draw_text("PRINTER: ADD IT IN CONFIG.TOML", 0, CENTER_Y, LABEL)
        if not bambu.available():
            return canvas.draw_text("PRINTER: PIP INSTALL PAHO-MQTT", 0, CENTER_Y, LABEL)
        s = self.status
        if s is None:
            return self.draw_status(canvas, "PRINTER") if self.last_error else 0
        if not self._visible(s):
            return 0  # idle: hide

        color = vivid(s.filament_color) if s.filament_color else None
        x = draw_logo(canvas, printer_icon(color), 0, 1) + 6
        label, state_color = STATES.get(s.state, (s.state, WHITE))

        # Line 1: name + state ... percent (right side). Line 2: the job's name.
        w1 = canvas.draw_text(self.name.upper() + "  ", x, LINE1_Y, WHITE, FONT)
        w1 += canvas.draw_text(label, x + w1, LINE1_Y, state_color, FONT)
        job = plain(s.job).upper().removesuffix(".GCODE.3MF").removesuffix(".3MF")
        if len(job) > MAX_JOB:
            job = job[:MAX_JOB - 3].rstrip() + "..."
        w2 = canvas.draw_text(job, x, LINE2_Y, WHITE, FONT)

        # Line 3 (small): ETA, filament with a color swatch, layer.
        bits: list[tuple[str, Color]] = []
        if s.state == "RUNNING" and s.remaining_min:
            bits.append((f"ETA {clock_label(datetime.now() + timedelta(minutes=s.remaining_min))}", LABEL))
        w3 = 0
        for text, c in bits:
            w3 += canvas.draw_text(text + "  ", x + w3, LINE3_Y, c, FONT_5X7)
        if s.filament:
            w3 += canvas.draw_text(s.filament.upper(), x + w3, LINE3_Y, LABEL, FONT_5X7) + 2
            if color:
                canvas.fill_rect(x + w3, LINE3_Y + 1, 5, 5, color)
                w3 += 5
            w3 += canvas.draw_text("  ", x + w3, LINE3_Y, LABEL, FONT_5X7)
        if s.total_layers:
            w3 += canvas.draw_text(f"LAYER {s.layer}/{s.total_layers}", x + w3, LINE3_Y, LABEL, FONT_5X7)

        pct = f"{s.percent}%"
        width = max(MIN_W, w1 + 8 + FONT.text_width(pct), w2, w3)
        canvas.draw_text(pct, x + width - FONT.text_width(pct), LINE1_Y, WHITE, FONT)

        # Progress bar across the bottom.
        done = round(width * min(100, s.percent) / 100)
        canvas.fill_rect(x, BAR_Y, width, BAR_H, TRACK)
        canvas.fill_rect(x, BAR_Y, done, BAR_H, state_color)
        if 0 < done < width:
            canvas.fill_rect(x + done, BAR_Y - 1, 1, BAR_H + 1, WHITE)
        return x + width

"""Software updates: what changed in this project lately (the latest changes pushed to
GitHub), and whether this device has them yet. The Pi updates itself every night around
4 AM, so after you push a change this says INSTALLS TONIGHT, and the next day INSTALLED.
Hidden when nothing changed in the last few days (unless "always" is on).

    [chip] SOFTWARE UPDATE  2 HOURS AGO     INSTALLED
    [chip] Add crypto and market movers screens
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, TWO_LINES, plain
from ...sources import github
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
CYAN: Color = (0, 200, 255)
GREEN: Color = (60, 220, 90)
GOLD: Color = (255, 200, 60)


def ago(when: datetime, now: datetime) -> str:
    secs = max(0, (now - when).total_seconds())
    if secs < 3600:
        return f"{max(1, int(secs // 60))} MIN AGO"
    if secs < 86400:
        h = int(secs // 3600)
        return f"{h} HOUR{'S' if h > 1 else ''} AGO"
    d = int(secs // 86400)
    return "YESTERDAY" if d == 1 else f"{d} DAYS AGO"


class UpdatesScreen(Screen):
    refresh_interval = 1800.0

    def __init__(self, repo: str = "ChrisMaxel/led-matrix", days: int = 3, count: int = 3, always: bool = False):
        self.repo = repo.strip().strip("/")
        self.days = max(1, int(days))
        self.count = max(1, min(10, int(count)))
        self.always = always
        self.changes: list[github.Change] | None = None
        self.latest: github.Change | None = None
        self.running = ""

    def update_data(self) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.days)
        changes = [c for c in github.recent_changes(self.repo, self.count + 5)
                   if not c.message.lower().startswith("merge")]
        self.running = github.running_version()
        self.latest = changes[0] if changes else None
        behind = bool(self.running and self.latest and self.latest.sha != self.running)
        recent = [c for c in changes if c.when >= cutoff][:self.count]
        if behind and not recent:
            recent = changes[:1]                 # an update is waiting: always say so
        self.changes = recent

    def draw(self, canvas: Canvas) -> int:
        if self.changes is None:
            if self.last_error:
                return canvas.draw_text("SOFTWARE UPDATES: CAN'T REACH GITHUB RIGHT NOW", 0, TWO_LINES[0] + 8,
                                        LABEL, FONT_MEDIUM)
            return self.draw_status(canvas, "UPDATES")
        if not self.changes:
            if not self.always or not self.latest:
                return 0
            from ...logo import draw as draw_chip

            draw_chip(canvas, 0, 4, 2.0)
            now = datetime.now(timezone.utc)
            w = canvas.draw_text("SOFTWARE UP TO DATE", 30, TWO_LINES[0], GREEN)
            return 30 + max(w, canvas.draw_text(f"LAST CHANGE {ago(self.latest.when, now)}: "
                                                f"{plain(self.latest.message)}", 30, TWO_LINES[1], LABEL, FONT_MEDIUM))
        from ...logo import draw as draw_chip

        draw_chip(canvas, 0, 4, 2.0)
        x = 30
        now = datetime.now(timezone.utc)
        latest = self.changes[0]
        installed = bool(self.running) and any(c.sha == self.running for c in self.changes[:1])
        behind = self.running and not installed
        top = canvas.draw_text("SOFTWARE UPDATE  ", x, TWO_LINES[0], CYAN)
        top += canvas.draw_text(ago(latest.when, now) + "   ", x + top, TWO_LINES[0], LABEL, FONT_MEDIUM)
        if installed:
            top += canvas.draw_text("INSTALLED", x + top, TWO_LINES[0], GREEN, FONT_MEDIUM)
        elif behind:
            top += canvas.draw_text("INSTALLS TONIGHT ABOUT 4 AM", x + top, TWO_LINES[0], GOLD, FONT_MEDIUM)
        messages = "   +   ".join(plain(c.message) for c in self.changes)
        bottom = canvas.draw_text(messages, x, TWO_LINES[1], WHITE, FONT_MEDIUM)
        return x + max(top, bottom)

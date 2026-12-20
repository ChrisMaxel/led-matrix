"""Spotify now playing. Takes no space in the ticker when nothing is playing.

    [logo] [art]  SONG TITLE
    [logo] [art]  ARTIST                               ON
    [logo] [art]  [=====progress=====] 1:23 / 3:45     KITCHEN
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...drawn_logos import spotify as spotify_logo
from ...fonts import CENTER_Y, FONT_MEDIUM, THREE_LINES, plain
from ...logos import ImageStore, draw_logo
from ...sources.spotify import NowPlaying, SpotifyClient
from ..base import Screen

SPOTIFY_GREEN: Color = (30, 215, 96)
WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
TRACK: Color = (60, 60, 60)        # unplayed part of the progress bar

ART = 30
FONT = FONT_MEDIUM
BAR_H = 3
MIN_BAR_W = 40


def clock(ms: int) -> str:
    s = ms // 1000
    return f"{s // 60}:{s % 60:02d}"


class SpotifyScreen(Screen):
    refresh_interval = 10.0     # check often so a new song shows up quickly

    def __init__(self, client_id: str, client_secret: str):
        self.client = SpotifyClient(client_id, client_secret)
        self.track: NowPlaying | None = None
        self.art = ImageStore("art/spotify", ART, "photo")

    def update_data(self) -> None:
        if not self.client.authorized():
            return
        track = self.client.now_playing()
        if track and track.art_url and track.art_id:
            try:
                self.art.ensure({track.art_id: [track.art_url]})
            except Exception:
                pass
        self.track = track
        self.refresh_interval = 10.0 if track and track.is_playing else 20.0

    def draw(self, canvas: Canvas) -> int:
        if not self.client.authorized():
            return canvas.draw_text("SPOTIFY: SEE README TO CONNECT", 0, CENTER_Y, LABEL)
        track = self.track
        if track is None or not track.is_playing:
            return 0  # nothing playing (or paused): hide

        x = draw_logo(canvas, spotify_logo(), 0, 1) + 6
        art = self.art.get(track.art_id)
        if art:
            x += draw_logo(canvas, art, x, 1) + 5
        w1 = canvas.draw_text(plain(track.title).upper(), x, THREE_LINES[0], WHITE, FONT)
        w2 = canvas.draw_text(plain(track.artist).upper(), x, THREE_LINES[1], SPOTIFY_GREEN, FONT)

        # Progress bar + time, together as wide as the title or artist.
        progress = track.progress_now()
        times = f"{clock(progress)} / {clock(track.duration_ms)}"
        times_w = FONT.text_width(times)
        bar_w = max(MIN_BAR_W, max(w1, w2) - times_w - 5)
        bar_y = THREE_LINES[2] + FONT.cap_top + (FONT.cap_height - BAR_H) // 2
        done = round(bar_w * progress / track.duration_ms) if track.duration_ms else 0
        canvas.fill_rect(x, bar_y, bar_w, BAR_H, TRACK)
        canvas.fill_rect(x, bar_y, done, BAR_H, SPOTIFY_GREEN)
        w3 = bar_w + 5 + canvas.draw_text(times, x + bar_w + 5, THREE_LINES[2], LABEL, FONT)
        x += max(w1, w2, w3)

        # Which device it's playing on, in its own column: "ON" over the name.
        if track.device:
            x += 10
            x += max(canvas.draw_text("ON", x, THREE_LINES[1], LABEL, FONT),
                     canvas.draw_text(plain(track.device).upper(), x, THREE_LINES[2], WHITE, FONT))
        return x

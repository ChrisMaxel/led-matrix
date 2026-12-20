"""Your own animated GIFs on the panel.

Put .gif files in assets/my-gifs/ (git never uploads that folder), or list GIF links on
the web page (Pixel art > Your GIFs). Each one is fitted to the panel's height; a small
one is repeated across the width. Links are downloaded once and kept in assets/cache/gifs/.
"""

from __future__ import annotations

import hashlib
import io
import urllib.request
from pathlib import Path

from PIL import Image, ImageSequence

from ...logos import ASSET_DIR
from .sprites import Animation

GIF_DIR = ASSET_DIR / "my-gifs"
CACHE = ASSET_DIR / "cache" / "gifs"
MAX_FRAMES = 240
MAX_BYTES = 12 * 1024 * 1024


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("GIF is too big (12 MB at most)")
    return data


def gif_bytes(name: str) -> bytes:
    """A GIF by link (downloaded once), file name in assets/my-gifs/, or path."""
    name = name.strip()
    if name.lower().startswith(("http://", "https://")):
        path = CACHE / (hashlib.sha1(name.encode()).hexdigest()[:16] + ".gif")
        if not path.exists():
            data = _download(name)
            CACHE.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return path.read_bytes()
    path = Path(name)
    if not path.is_absolute():
        path = GIF_DIR / name if (GIF_DIR / name).exists() else ASSET_DIR.parent / name
    return path.read_bytes()


def all_gif_names(listed: list[str]) -> list[str]:
    """The GIFs listed in the settings plus every .gif in assets/my-gifs/."""
    names = [n for n in listed if str(n).strip()]
    if GIF_DIR.exists():
        names += sorted(p.name for p in GIF_DIR.glob("*.gif") if p.name not in names)
    return names


def load(data: bytes, width: int, height: int, tile: bool = True) -> tuple[list[bytes], list[float]]:
    """A GIF -> its frames as raw RGB pictures the size of the panel, and each frame's time."""
    src = Image.open(io.BytesIO(data))
    frames, times = [], []
    for n, frame in enumerate(ImageSequence.Iterator(src)):
        if n >= MAX_FRAMES:
            break
        rgba = frame.convert("RGBA")
        k = min(height / rgba.height, width / rgba.width)
        size = (max(1, round(rgba.width * k)), max(1, round(rgba.height * k)))
        small = rgba.resize(size, Image.NEAREST if k >= 1 or max(rgba.size) <= 64 else Image.LANCZOS)
        out = Image.new("RGB", (width, height))
        copies = max(1, (width + 6) // (size[0] + 6)) if tile and size[0] * 3 <= width else 1
        total = copies * size[0] + (copies - 1) * 6
        x = (width - total) // 2
        for _ in range(copies):
            out.paste(small, (x, (height - size[1]) // 2), small)
            x += size[0] + 6
        frames.append(out.tobytes())
        times.append(max(0.02, (frame.info.get("duration") or 100) / 1000))
    return frames, times


class GifPlayer(Animation):
    """Plays the GIFs the pixel-art screen loaded (options["_gifs"]), one per showing."""

    title = "Your GIFs"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        gifs = options.get("_gifs") or []
        self.frames, self.times = rng.choice(gifs) if gifs else ([bytes(width * height * 3)], [1.0])
        self.n, self.left = 0, self.times[0]

    def step(self, dt):
        super().step(dt)
        self.left -= dt
        while self.left <= 0:
            self.n = (self.n + 1) % len(self.frames)
            self.left += self.times[self.n]

    def image(self):
        return Image.frombytes("RGB", (self.w, self.h), self.frames[self.n])

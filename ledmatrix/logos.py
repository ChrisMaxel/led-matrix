"""Team logos and player headshots, shrunk to a few pixels for the LED matrix.

Images are downloaded once from ESPN, cropped, scaled down, made LED-friendly,
and cached as small PNGs under assets/. To regenerate all team logos:

    python -m ledmatrix.logos nfl

Requires Pillow (pip install pillow). Without it, screens fall back to text only.
"""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from .canvas import Canvas, Color

try:
    from PIL import Image, ImageEnhance, ImageFilter
except ImportError:  # images are optional
    Image = None

LOGO_SIZE = 30       # full height: spans both 16-pixel lines
HEADSHOT_SIZE = 30   # spans both lines
VERSION = 2          # bump when processing changes, so cached images regenerate
ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"
ALPHA_CUTOFF = 90    # pixels more transparent than this are left dark
DARK_CUTOFF = 40     # near-black pixels (outlines) are dropped: they're invisible on LEDs

Pixels = list[list[Color | None]]  # None = transparent


def available() -> bool:
    return Image is not None


def logo_path(league: str, abbr: str, size: int = LOGO_SIZE) -> Path:
    return ASSET_DIR / "logos" / league / f"{abbr.lower()}_{size}_v{VERSION}.png"


def _led_pixel(r: int, g: int, b: int, a: int) -> tuple[int, int, int, int]:
    """Make one pixel LED-friendly: drop see-through and near-black, lift dark colors."""
    peak = max(r, g, b)
    if a < ALPHA_CUTOFF or peak < DARK_CUTOFF:
        return (0, 0, 0, 0)
    boost = min(3.0, (255 / peak) ** 0.6)  # navy -> visible blue, bright colors unchanged
    return (min(255, round(r * boost)), min(255, round(g * boost)), min(255, round(b * boost)), 255)


def _remove_solid_background(img: "Image.Image", tolerance: int = 40) -> "Image.Image":
    """For logos saved without transparency (e.g. white on black), make the
    background color, taken from the corners, transparent."""
    if img.getchannel("A").getextrema()[0] < 255:
        return img  # already has transparency
    w, h = img.size
    corners = [img.getpixel(p)[:3] for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    bg = max(set(corners), key=corners.count)
    data = [(r, g, b, 0) if max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2])) <= tolerance
            else (r, g, b, a) for r, g, b, a in img.getdata()]
    out = img.copy()
    out.putdata(data)
    return out


def _lighten_dark_logo(img: "Image.Image") -> "Image.Image":
    """Company logos are often solid black (Apple, Nike), which LEDs can't show.
    If most of the logo is near-black, draw those parts white instead, like a
    dark-mode version of the logo. (Not used for team logos, where black is
    usually just an outline that's better dropped.)"""
    opaque = [p for p in img.getdata() if p[3] >= 128]
    dark = sum(1 for r, g, b, a in opaque if max(r, g, b) < 80)
    if not opaque or dark / len(opaque) < 0.5:
        return img
    out = img.copy()
    out.putdata([(235 - max(r, g, b) // 3,) * 3 + (a,) if max(r, g, b) < 80 else (r, g, b, a)
                 for r, g, b, a in img.getdata()])
    return out


def _logo_palette(img: "Image.Image", colors: int = 10) -> "Image.Image":
    """The logo's main colors, taken from its opaque pixels at a moderate size."""
    sample = img.copy()
    sample.thumbnail((160, 160))
    opaque = [p[:3] for p in sample.getdata() if p[3] > 200] or [(255, 255, 255)]
    strip = Image.new("RGB", (len(opaque), 1))
    strip.putdata(opaque)
    return strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)


def shrink(source: bytes, size: int, kind: str = "logo") -> "Image.Image":
    """Crop, fit into size x size (keeping shape), and make LED-friendly.

    kind="logo": trim transparent edges, punch up the colors.
    kind="face": crop a headshot photo to a square around the head.
    """
    img = Image.open(io.BytesIO(source)).convert("RGBA")
    if kind == "flag":
        # A flag: the whole rectangle (its color bands touch the edges), fitted, keeping shape.
        rgb = img.convert("RGB")
        rgb.thumbnail((size, size), Image.LANCZOS)
        rgb = ImageEnhance.Color(rgb).enhance(1.25)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        out.paste(rgb, ((size - rgb.width) // 2, (size - rgb.height) // 2))
        return out
    if kind == "photo":
        # Album art, game icons: crop to a centered square, keep the picture as is.
        rgb = img.convert("RGB")
        side = min(rgb.size)
        left, top = (rgb.width - side) // 2, (rgb.height - side) // 2
        rgb = rgb.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.1)
        return rgb.convert("RGBA")
    if kind == "face":
        # ESPN headshots are head-and-shoulders; crop tight around the head.
        side = round(img.height * 0.72)
        left, top = (img.width - side) // 2, round(img.height * 0.02)
        img = img.crop((left, top, left + side, top + side))
        # Smooth photo noise at full size so the tiny version isn't speckled.
        rgb = img.convert("RGB").filter(ImageFilter.MedianFilter(5))
        img = Image.merge("RGBA", (*rgb.split(), img.getchannel("A")))
        img = img.resize((size, size), Image.LANCZOS)
        # Keep the shading (no color lifting), just a touch more contrast.
        rgb = ImageEnhance.Contrast(img.convert("RGB")).enhance(1.15)
        img = Image.merge("RGBA", (*rgb.split(), img.getchannel("A")))
        img.putdata([(r, g, b, 255) if a >= ALPHA_CUTOFF else (0, 0, 0, 0)
                     for r, g, b, a in img.getdata()])
    else:
        img = _remove_solid_background(img)
        if kind == "brand":
            img = _lighten_dark_logo(img)
        if max(img.size) <= size:
            # Already hand-made pixel art at this size: use it pixel-for-pixel.
            out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            out.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
            return out
        bbox = img.getchannel("A").getbbox()
        if bbox:
            img = img.crop(bbox)
        palette = _logo_palette(img)
        img.thumbnail((size, size), Image.LANCZOS)
        # Snap every pixel to the logo's own colors: crisp edges instead of blurry blends.
        rgb = img.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGB")
        rgb = ImageEnhance.Color(rgb).enhance(1.3)
        img = Image.merge("RGBA", (*rgb.split(), img.getchannel("A")))
        img.putdata([_led_pixel(r, g, b, 255 if a >= 128 else 0) for r, g, b, a in img.getdata()])
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    return out


def _visibility(img: "Image.Image") -> float:
    """How much light an image puts out: lit pixel count weighted by brightness."""
    return sum(max(r, g, b) for r, g, b, a in img.getdata() if a) / 255


def save_image(sources: list[bytes], path: Path, size: int, kind: str = "logo",
               prefer_first: bool = False) -> Path:
    """Shrink each candidate image and keep the one that shows up best on LEDs.

    prefer_first: keep the first candidate unless it's much dimmer than the best
    (e.g. a solid-black logo), so a fallback version is only used when needed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    images = [shrink(s, size, kind) for s in sources]
    best = max(images, key=_visibility)
    if prefer_first and _visibility(images[0]) >= 0.3 * _visibility(best):
        best = images[0]
    best.save(path)
    return path


def load_pixels(path: Path) -> Pixels:
    img = Image.open(path).convert("RGBA")
    rows = []
    for y in range(img.height):
        row = []
        for x in range(img.width):
            r, g, b, a = img.getpixel((x, y))
            row.append((r, g, b) if a >= ALPHA_CUTOFF else None)
        rows.append(row)
    return rows


def draw_logo(canvas: Canvas, pixels: Pixels, x: int, y: int) -> int:
    """Draw an image with its top-left at (x, y). Returns its width."""
    for dy, row in enumerate(pixels):
        for dx, color in enumerate(row):
            if color is not None:
                canvas.set_pixel(x + dx, y + dy, color)
    return len(pixels[0]) if pixels else 0


# Your own icons that stay on this computer: git ignores this folder, so a company's
# logo or anything personal never goes to GitHub. Looked in before assets/icons/.
MY_ICON_DIR = ASSET_DIR / "my-icons"


def local_icon(name: str) -> Path | None:
    """A PNG for an icon name: assets/my-icons/<name>.png, assets/icons/<name>.png, or a
    path ("photos/dog.png", relative to the project). None if there's no such file."""
    path = Path(name)
    if path.suffix:
        path = path if path.is_absolute() else ASSET_DIR.parent / path
        return path if path.exists() else None
    for folder in (MY_ICON_DIR, ASSET_DIR / "icons"):
        candidate = folder / f"{name}.png"
        if candidate.exists():
            return candidate
    return None


def custom_logo(name: str, size: int = LOGO_SIZE, kind: str = "logo") -> Pixels | None:
    """An image by name: your own PNG (local_icon), or else one found online: the best
    emoji for a word ("tennis", "tennis#2" for the next match) or a website's icon
    ("site:github.com"). See sources/iconsearch.py.

    Shrunk once and cached under assets/cache/icons/. None if there's nothing (or the
    lookup failed; it's tried again on the next update). Downloads, so call it from
    update_data(), never from draw().
    """
    if not available() or not name:
        return None
    tag = "" if kind == "logo" else f"_{kind}"
    path = local_icon(name)
    if path is not None:
        cached = ASSET_DIR / "cache" / "icons" / f"{path.stem}{tag}_{size}_v{VERSION}.png"
        if not cached.exists():
            save_image([path.read_bytes()], cached, size, kind)
        return load_pixels(cached)
    cached = online_icon_path(name, size, kind)
    if cached is None:
        return None
    if not cached.exists():
        from .sources import iconsearch

        try:
            data = iconsearch.fetch(name)[0]
            save_image([data], cached, size, kind)
        except Exception:                     # no match, or offline: no icon for now
            return None
    return load_pixels(cached)


def online_icon_path(name: str, size: int = LOGO_SIZE, kind: str = "logo") -> Path | None:
    """Where an online icon is cached, or None if the name can't be looked up online."""
    from .sources import iconsearch

    parsed = iconsearch.parse(name)
    if parsed is None:
        return None
    source, query, index = parsed
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source}-{query}-{index}").strip("-")
    tag = "" if kind == "logo" else f"_{kind}"
    return ASSET_DIR / "cache" / "icons" / "online" / f"{slug}{tag}_{size}_v{VERSION}.png"


def pixels_png(pixels: Pixels, scale: int = 4) -> bytes:
    """A small image as a PNG on black, blown up with sharp pixels (the web page's preview)."""
    h, w = len(pixels), len(pixels[0]) if pixels else 0
    img = Image.new("RGB", (max(1, w), max(1, h)))
    for y, row in enumerate(pixels):
        for x, color in enumerate(row):
            if color is not None:
                img.putpixel((x, y), color)
    out = io.BytesIO()
    img.resize((max(1, w) * scale, max(1, h) * scale), Image.NEAREST).save(out, "PNG")
    return out.getvalue()


class ImageStore:
    """In-memory cache of small images, backed by PNGs on disk.

    Call ensure() from update_data() (it may download); get() is safe in draw().
    """

    def __init__(self, folder: str, size: int, kind: str = "logo", prefer_first: bool = False):
        self.folder = ASSET_DIR / folder
        self.size = size
        self.kind = kind
        self.prefer_first = prefer_first  # see save_image()
        self._pixels: dict[str, Pixels] = {}

    def path(self, key: str) -> Path:
        return self.folder / f"{key.lower()}_{self.size}_v{VERSION}.png"

    def get(self, key: str) -> Pixels | None:
        return self._pixels.get(key)

    def ensure(self, urls: dict[str, tuple[str, ...] | list[str]]) -> None:
        """Make sure each key's image is loaded, downloading any that aren't cached."""
        if not available():
            return
        from .sources.espn import download

        for key, candidates in urls.items():
            if key in self._pixels or not candidates:
                continue
            path = self.path(key)
            if not path.exists():
                sources = []
                for url in candidates:  # use whichever versions download
                    try:
                        sources.append(download(url))
                    except Exception:
                        if url == candidates[-1] and not sources:
                            raise
                save_image(sources, path, self.size, self.kind, self.prefer_first)
            self._pixels[key] = load_pixels(path)


def LogoStore(league: str, size: int = LOGO_SIZE) -> ImageStore:
    return ImageStore(f"logos/{league}", size, "logo")


def HeadshotStore(league: str, size: int = HEADSHOT_SIZE) -> ImageStore:
    return ImageStore(f"headshots/{league}", size, "face")


def generate_all(sport: str, league: str, size: int = LOGO_SIZE) -> list[Path]:
    """Download and shrink every team's logo in a league."""
    from .sources.espn import download, league_teams

    paths = []
    for abbr, info in sorted(league_teams(sport, league).items()):
        if info.logo_urls:
            path = logo_path(league, abbr, size)
            paths.append(save_image([download(u) for u in info.logo_urls], path, size))
            print(f"  {abbr:4} -> {path}")
    return paths


if __name__ == "__main__":
    if not available():
        sys.exit("Pillow is required: pip install pillow")
    league = sys.argv[1] if len(sys.argv) > 1 else "nfl"
    size = int(sys.argv[2]) if len(sys.argv) > 2 else LOGO_SIZE
    sport = {"nfl": "football", "college-football": "football", "nba": "basketball",
             "mlb": "baseball", "nhl": "hockey"}.get(league, "football")
    print(f"Generating {league.upper()} logos ({size}x{size})...")
    print(f"Done: {len(generate_all(sport, league, size))} logos.")

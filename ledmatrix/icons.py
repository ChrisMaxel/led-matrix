"""12x12 pixel-art icons, built by layering small parts.

Each part is row art where every letter is a palette color and '.' is
transparent. To tweak an icon, edit the art below; to add one, add an
entry to ICONS listing (part, x offset, y offset) layers, drawn in order.
"""

from __future__ import annotations

from .canvas import Canvas, Color

ICON_SIZE = 12

PALETTE: dict[str, Color] = {
    "Y": (255, 200, 0),     # sun
    "M": (235, 230, 190),   # moon
    "W": (225, 225, 235),   # light cloud
    "G": (140, 140, 155),   # dark cloud / fog
    "B": (60, 140, 255),    # rain
    "L": (255, 235, 60),    # lightning
    "S": (255, 255, 255),   # snow
}

PARTS: dict[str, list[str]] = {
    "sun": [
        ".....YY.....",
        ".Y...YY...Y.",
        "..Y......Y..",
        "....YYYY....",
        "...YYYYYY...",
        "YY.YYYYYY.YY",
        "YY.YYYYYY.YY",
        "...YYYYYY...",
        "....YYYY....",
        "..Y......Y..",
        ".Y...YY...Y.",
        ".....YY.....",
    ],
    "moon": [
        "....MMM.....",
        "..MMM.......",
        ".MMM........",
        ".MM.........",
        "MMM.........",
        "MMM.........",
        "MMMM........",
        "MMMM......M.",
        ".MMMM....MM.",
        ".MMMMMMMMMM.",
        "..MMMMMMMM..",
        "....MMMM....",
    ],
    "sun_small": [
        "...Y...",
        ".Y...Y.",
        "..YYY..",
        "Y.YYY.Y",
        "..YYY..",
        ".Y...Y.",
        "...Y...",
    ],
    "moon_small": [
        "..MM...",
        ".MM....",
        "MM.....",
        "MM.....",
        "MMM..M.",
        ".MMMMM.",
        "..MMM..",
    ],
    "cloud": [
        ".....WWW....",
        "....WWWWW...",
        "..WWWWWWWWW.",
        ".WWWWWWWWWWW",
        "WWWWWWWWWWWW",
        "WWWWWWWWWWWW",
        ".WWWWWWWWWW.",
    ],
    "cloud_dark": [
        ".....GGG....",
        "....GGGGG...",
        "..GGGGGGGGG.",
        ".GGGGGGGGGGG",
        "GGGGGGGGGGGG",
        "GGGGGGGGGGGG",
        ".GGGGGGGGGG.",
    ],
    "cloud_small": [
        "....WWW...",
        "..WWWWWW..",
        ".WWWWWWWWW",
        "WWWWWWWWWW",
        "WWWWWWWWWW",
        ".WWWWWWWW.",
    ],
    "cloud_small_dark": [
        "....GGG...",
        "..GGGGGG..",
        ".GGGGGGGGG",
        "GGGGGGGGGG",
        "GGGGGGGGGG",
        ".GGGGGGGG.",
    ],
    "drizzle": [
        "...B.....B..",
        "..B.....B...",
        "......B.....",
        ".....B......",
    ],
    "rain": [
        "..B...B...B.",
        ".B...B...B..",
        "....B...B...",
        "...B...B....",
    ],
    "snow": [
        ".S....S...S.",
        "...S....S...",
        ".S....S...S.",
        "...S....S...",
    ],
    "bolt": [
        "..LL",
        ".LL.",
        "LLLL",
        ".LL.",
        "LL..",
        "L...",
    ],
    "fog": [
        "GGGGGGGGGG..",
        "............",
        "..GGGGGGGGGG",
        "............",
        "GGGGGGGGGG..",
    ],
}

ICONS: dict[str, list[tuple[str, int, int]]] = {
    "clear_day": [("sun", 0, 0)],
    "clear_night": [("moon", 0, 0)],
    "partly_cloudy_day": [("sun_small", 0, 0), ("cloud_small", 2, 5)],
    "partly_cloudy_night": [("moon_small", 0, 0), ("cloud_small", 2, 5)],
    "cloudy": [("cloud_small_dark", 2, 1), ("cloud", 0, 4)],
    "fog": [("cloud_small", 1, 0), ("fog", 0, 7)],
    "drizzle": [("cloud", 0, 0), ("drizzle", 0, 8)],
    "rain": [("cloud_dark", 0, 0), ("rain", 0, 8)],
    "snow": [("cloud", 0, 0), ("snow", 0, 8)],
    "thunderstorm": [("cloud_dark", 0, 0), ("bolt", 5, 6), ("rain", -6, 8)],
}


# One-color 12x12 icons, drawn in whatever color you pass (e.g. a route's color).
MONO_ICONS: dict[str, list[str]] = {
    "briefcase": [
        "............",
        "....####....",
        "....#..#....",
        "############",
        "############",
        "############",
        "#####..#####",
        "############",
        "############",
        "############",
        "############",
        "............",
    ],
    "heart": [
        "............",
        ".###....###.",
        "#####..#####",
        "############",
        "############",
        "############",
        ".##########.",
        "..########..",
        "...######...",
        "....####....",
        ".....##.....",
        "............",
    ],
    "house": [
        ".....##.....",
        "....####....",
        "...######...",
        "..########..",
        ".##########.",
        "############",
        ".##########.",
        ".##########.",
        ".####..####.",
        ".####..####.",
        ".####..####.",
        "............",
    ],
    "car": [
        "............",
        "............",
        "...######...",
        "..#..##..#..",
        ".#...##...#.",
        "############",
        "############",
        "############",
        ".##......##.",
        ".##......##.",
        "............",
        "............",
    ],
    "star": [
        ".....##.....",
        ".....##.....",
        "....####....",
        "############",
        ".##########.",
        "..########..",
        "...######...",
        "..########..",
        "..###..###..",
        ".###....###.",
        ".##......##.",
        "............",
    ],
    "building": [
        "..########..",
        "..##.##.##..",
        "..########..",
        "..##.##.##..",
        "..########..",
        "..##.##.##..",
        "..########..",
        "..##.##.##..",
        "..########..",
        "..###..###..",
        "..###..###..",
        "............",
    ],
    "school": [
        "............",
        ".....##.....",
        "...######...",
        ".##########.",
        "############",
        ".##########.",
        "...######..#",
        "...######..#",
        "....####...#",
        "...........#",
        "..........##",
        "............",
    ],
    "cart": [
        "............",
        "##..........",
        ".#..........",
        ".##########.",
        ".#########..",
        "..########..",
        "..#######...",
        "..#.........",
        "..########..",
        "...##...##..",
        "...##...##..",
        "............",
    ],
    "dumbbell": [
        "............",
        "............",
        ".##......##.",
        "###......###",
        "###......###",
        "############",
        "############",
        "###......###",
        "###......###",
        ".##......##.",
        "............",
        "............",
    ],
}


def draw_mono_icon(canvas: Canvas, name: str, x: int, y: int, color: Color, scale: int = 1) -> bool:
    """Draw a one-color icon (scale=2 for 24x24). Returns False if there's no icon by that name."""
    art = MONO_ICONS.get(name)
    if not art:
        return False
    for dy, row in enumerate(art):
        for dx, ch in enumerate(row):
            if ch == "#":
                canvas.fill_rect(x + dx * scale, y + dy * scale, scale, scale, color)
    return True


def draw_icon(canvas: Canvas, name: str, x: int, y: int, scale: int = 1) -> None:
    """Draw an icon with its top-left at (x, y). scale=2 draws it 24x24."""
    for part_name, dx, dy in ICONS[name]:
        for row_i, row in enumerate(PARTS[part_name]):
            for col_i, key in enumerate(row):
                px, py = dx + col_i, dy + row_i
                if key != "." and 0 <= px < ICON_SIZE and 0 <= py < ICON_SIZE:
                    canvas.fill_rect(x + px * scale, y + py * scale, scale, scale, PALETTE[key])


def draw_icon_fit(canvas: Canvas, name: str, x: int, y: int, width: int, height: int) -> None:
    """Draw an icon stretched to width x height (nearest pixel, so it stays crisp).

    For spots where double size (24x24) doesn't quite fit, e.g. 24x21 under a line
    of text: a few rows are drawn 1 pixel tall instead of 2.
    """
    grid = Canvas(ICON_SIZE, ICON_SIZE)
    lit = [[False] * ICON_SIZE for _ in range(ICON_SIZE)]
    for part_name, dx, dy in ICONS[name]:
        for row_i, row in enumerate(PARTS[part_name]):
            for col_i, key in enumerate(row):
                px, py = dx + col_i, dy + row_i
                if key != "." and 0 <= px < ICON_SIZE and 0 <= py < ICON_SIZE:
                    grid.pixels[py][px] = PALETTE[key]
                    lit[py][px] = True
    for oy in range(height):
        sy = oy * ICON_SIZE // height
        for ox in range(width):
            sx = ox * ICON_SIZE // width
            if lit[sy][sx]:
                canvas.set_pixel(x + ox, y + oy, grid.pixels[sy][sx])

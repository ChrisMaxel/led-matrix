"""Bitmap fonts for the LED matrix.

Glyphs are stored column-by-column: each int is one vertical column of
pixels, where bit 0 is the top row and bit 6 is the bottom row.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

class BitmapFont:
    def __init__(self, glyphs: dict[str, tuple[int, ...]], height: int, fallback: str = "?",
                 cap_top: int = 0, cap_height: int | None = None, spacing: int = 1):
        self.glyphs = glyphs
        self.spacing = spacing                    # blank columns between letters
        self.height = height
        self.fallback = fallback
        self.cap_top = cap_top                    # first row of capital letters
        self.cap_height = cap_height or height    # rows from top of caps to the baseline

    def top_for(self, line_top: int, line_height: int) -> int:
        """y to draw at so capitals sit centered in a line of line_height rows."""
        return line_top + (line_height - self.cap_height) // 2 - self.cap_top

    @classmethod
    def from_rows(cls, art: dict[str, str], height: int) -> "BitmapFont":
        """Build a font from row art: '#' = lit, '.' = off, rows separated by spaces."""
        glyphs = {}
        for ch, rows_text in art.items():
            rows = rows_text.split()
            assert len(rows) == height, f"glyph {ch!r} needs {height} rows"
            cols = tuple(
                sum(1 << y for y, row in enumerate(rows) if row[x] == "#")
                for x in range(len(rows[0]))
            )
            glyphs[ch] = cols
        return cls(glyphs, height)

    def glyph(self, ch: str) -> tuple[int, ...]:
        return (
            self.glyphs.get(ch)
            or self.glyphs.get(ch.upper())
            or self.glyphs[self.fallback]
        )

    def text_width(self, text: str, scale: int = 1, spacing: int | None = None) -> int:
        if not text:
            return 0
        spacing = self.spacing if spacing is None else spacing
        cols = sum(len(self.glyph(ch)) for ch in text)
        return (cols + spacing * (len(text) - 1)) * scale


def load_bdf(path: Path, keep: str | None = None) -> BitmapFont:
    """Load a BDF bitmap font (the format rpi-rgb-led-matrix uses).

    Each glyph is trimmed to its inked columns, so text is set proportionally
    (an "I" is narrower than a "W") with one blank column between letters.
    keep: only load these characters (default: printable ASCII plus a few symbols).
    """
    wanted = set(keep or LOAD_CHARS)
    lines = path.read_text(encoding="latin-1").splitlines()
    props: dict[str, int] = {}
    raw: dict[str, tuple[int, int, int, int, int, list[int]]] = {}
    i = 0
    while i < len(lines):
        parts = lines[i].split()
        if parts and parts[0] in ("FONT_ASCENT", "FONT_DESCENT"):
            props[parts[0]] = int(parts[1])
        elif parts and parts[0] == "STARTCHAR":
            enc = dwidth = 0
            bbx = (0, 0, 0, 0)
            rows: list[int] = []
            while not lines[i].startswith("ENDCHAR"):
                p = lines[i].split()
                if p[0] == "ENCODING":
                    enc = int(p[1])
                elif p[0] == "DWIDTH":
                    dwidth = int(p[1])
                elif p[0] == "BBX":
                    bbx = tuple(int(v) for v in p[1:5])  # type: ignore[assignment]
                elif p[0] == "BITMAP":
                    i += 1
                    while not lines[i].startswith("ENDCHAR"):
                        rows.append(int(lines[i], 16))
                        i += 1
                    break
                i += 1
            if 0 <= enc < 0x110000 and chr(enc) in wanted:
                raw[chr(enc)] = (dwidth, *bbx, rows)
        i += 1

    ascent, descent = props["FONT_ASCENT"], props["FONT_DESCENT"]
    height = ascent + descent
    glyphs: dict[str, tuple[int, ...]] = {}
    for ch, (dwidth, w, h, xoff, yoff, rows) in raw.items():
        row_bytes = (w + 7) // 8
        top = ascent - (yoff + h)
        cols = [0] * max(dwidth, xoff + w)
        for r, bits in enumerate(rows):
            y = top + r
            if not 0 <= y < height:
                continue
            for c in range(w):
                if bits >> (row_bytes * 8 - 1 - c) & 1:
                    cols[xoff + c] |= 1 << y
        inked = [c for c, v in enumerate(cols) if v]
        if inked:
            glyphs[ch] = tuple(cols[inked[0]:inked[-1] + 1])
        else:  # space: keep most of its advance as blank columns
            glyphs[ch] = (0,) * max(1, dwidth - 2)

    def ink_rows(chars: str) -> tuple[int, int]:
        bits = 0
        for ch in chars:
            for col in glyphs.get(ch, ()):
                bits |= col
        rows_lit = [y for y in range(height) if bits >> y & 1]
        return rows_lit[0], rows_lit[-1]

    cap_top, cap_bottom = ink_rows("HEBX0")
    return BitmapFont(glyphs, height, cap_top=cap_top, cap_height=cap_bottom - cap_top + 1)


# Printable ASCII plus the symbols the screens use, and accented letters (é, ñ, ü, ¿...)
# for the language phrases. plain() still turns accents into plain letters elsewhere.
ACCENTED = "¡¿" + "".join(chr(c) for c in range(0xC0, 0x100) if chr(c) not in "×÷")
CHARSET = "".join(chr(c) for c in range(0x20, 0x7F)) + "°→▲▼•·€£"
LOAD_CHARS = CHARSET + ACCENTED


# Classic 5x7 font covering printable ASCII (0x20 ' ' through 0x7E '~').
_5X7_DATA = [
    (0x00, 0x00, 0x00, 0x00, 0x00),  # ' '
    (0x00, 0x00, 0x5F, 0x00, 0x00),  # !
    (0x00, 0x07, 0x00, 0x07, 0x00),  # "
    (0x14, 0x7F, 0x14, 0x7F, 0x14),  # #
    (0x24, 0x2A, 0x7F, 0x2A, 0x12),  # $
    (0x23, 0x13, 0x08, 0x64, 0x62),  # %
    (0x36, 0x49, 0x55, 0x22, 0x50),  # &
    (0x00, 0x00, 0x07, 0x00, 0x00),  # '
    (0x00, 0x1C, 0x22, 0x41, 0x00),  # (
    (0x00, 0x41, 0x22, 0x1C, 0x00),  # )
    (0x14, 0x08, 0x3E, 0x08, 0x14),  # *
    (0x08, 0x08, 0x3E, 0x08, 0x08),  # +
    (0x00, 0x50, 0x30, 0x00, 0x00),  # ,
    (0x08, 0x08, 0x08, 0x08, 0x08),  # -
    (0x00, 0x60, 0x60, 0x00, 0x00),  # .
    (0x20, 0x10, 0x08, 0x04, 0x02),  # /
    (0x3E, 0x51, 0x49, 0x45, 0x3E),  # 0
    (0x00, 0x42, 0x7F, 0x40, 0x00),  # 1
    (0x42, 0x61, 0x51, 0x49, 0x46),  # 2
    (0x21, 0x41, 0x45, 0x4B, 0x31),  # 3
    (0x18, 0x14, 0x12, 0x7F, 0x10),  # 4
    (0x27, 0x45, 0x45, 0x45, 0x39),  # 5
    (0x3C, 0x4A, 0x49, 0x49, 0x30),  # 6
    (0x01, 0x71, 0x09, 0x05, 0x03),  # 7
    (0x36, 0x49, 0x49, 0x49, 0x36),  # 8
    (0x06, 0x49, 0x49, 0x29, 0x1E),  # 9
    (0x00, 0x36, 0x36, 0x00, 0x00),  # :
    (0x00, 0x56, 0x36, 0x00, 0x00),  # ;
    (0x08, 0x14, 0x22, 0x41, 0x00),  # <
    (0x14, 0x14, 0x14, 0x14, 0x14),  # =
    (0x00, 0x41, 0x22, 0x14, 0x08),  # >
    (0x02, 0x01, 0x51, 0x09, 0x06),  # ?
    (0x32, 0x49, 0x79, 0x41, 0x3E),  # @
    (0x7E, 0x11, 0x11, 0x11, 0x7E),  # A
    (0x7F, 0x49, 0x49, 0x49, 0x36),  # B
    (0x3E, 0x41, 0x41, 0x41, 0x22),  # C
    (0x7F, 0x41, 0x41, 0x22, 0x1C),  # D
    (0x7F, 0x49, 0x49, 0x49, 0x41),  # E
    (0x7F, 0x09, 0x09, 0x09, 0x01),  # F
    (0x3E, 0x41, 0x49, 0x49, 0x7A),  # G
    (0x7F, 0x08, 0x08, 0x08, 0x7F),  # H
    (0x00, 0x41, 0x7F, 0x41, 0x00),  # I
    (0x20, 0x40, 0x41, 0x3F, 0x01),  # J
    (0x7F, 0x08, 0x14, 0x22, 0x41),  # K
    (0x7F, 0x40, 0x40, 0x40, 0x40),  # L
    (0x7F, 0x02, 0x0C, 0x02, 0x7F),  # M
    (0x7F, 0x04, 0x08, 0x10, 0x7F),  # N
    (0x3E, 0x41, 0x41, 0x41, 0x3E),  # O
    (0x7F, 0x09, 0x09, 0x09, 0x06),  # P
    (0x3E, 0x41, 0x51, 0x21, 0x5E),  # Q
    (0x7F, 0x09, 0x19, 0x29, 0x46),  # R
    (0x46, 0x49, 0x49, 0x49, 0x31),  # S
    (0x01, 0x01, 0x7F, 0x01, 0x01),  # T
    (0x3F, 0x40, 0x40, 0x40, 0x3F),  # U
    (0x1F, 0x20, 0x40, 0x20, 0x1F),  # V
    (0x3F, 0x40, 0x38, 0x40, 0x3F),  # W
    (0x63, 0x14, 0x08, 0x14, 0x63),  # X
    (0x07, 0x08, 0x70, 0x08, 0x07),  # Y
    (0x61, 0x51, 0x49, 0x45, 0x43),  # Z
    (0x00, 0x7F, 0x41, 0x41, 0x00),  # [
    (0x02, 0x04, 0x08, 0x10, 0x20),  # backslash
    (0x00, 0x41, 0x41, 0x7F, 0x00),  # ]
    (0x04, 0x02, 0x01, 0x02, 0x04),  # ^
    (0x40, 0x40, 0x40, 0x40, 0x40),  # _
    (0x00, 0x01, 0x02, 0x04, 0x00),  # `
    (0x20, 0x54, 0x54, 0x54, 0x78),  # a
    (0x7F, 0x48, 0x44, 0x44, 0x38),  # b
    (0x38, 0x44, 0x44, 0x44, 0x20),  # c
    (0x38, 0x44, 0x44, 0x48, 0x7F),  # d
    (0x38, 0x54, 0x54, 0x54, 0x18),  # e
    (0x08, 0x7E, 0x09, 0x01, 0x02),  # f
    (0x08, 0x54, 0x54, 0x54, 0x3C),  # g
    (0x7F, 0x08, 0x04, 0x04, 0x78),  # h
    (0x00, 0x44, 0x7D, 0x40, 0x00),  # i
    (0x20, 0x40, 0x44, 0x3D, 0x00),  # j
    (0x7F, 0x10, 0x28, 0x44, 0x00),  # k
    (0x00, 0x41, 0x7F, 0x40, 0x00),  # l
    (0x7C, 0x04, 0x18, 0x04, 0x78),  # m
    (0x7C, 0x08, 0x04, 0x04, 0x78),  # n
    (0x38, 0x44, 0x44, 0x44, 0x38),  # o
    (0x7C, 0x14, 0x14, 0x14, 0x08),  # p
    (0x08, 0x14, 0x14, 0x18, 0x7C),  # q
    (0x7C, 0x08, 0x04, 0x04, 0x08),  # r
    (0x48, 0x54, 0x54, 0x54, 0x20),  # s
    (0x04, 0x3F, 0x44, 0x40, 0x20),  # t
    (0x3C, 0x40, 0x40, 0x20, 0x7C),  # u
    (0x1C, 0x20, 0x40, 0x20, 0x1C),  # v
    (0x3C, 0x40, 0x30, 0x40, 0x3C),  # w
    (0x44, 0x28, 0x10, 0x28, 0x44),  # x
    (0x0C, 0x50, 0x50, 0x50, 0x3C),  # y
    (0x44, 0x64, 0x54, 0x4C, 0x44),  # z
    (0x00, 0x08, 0x36, 0x41, 0x00),  # {
    (0x00, 0x00, 0x7F, 0x00, 0x00),  # |
    (0x00, 0x41, 0x36, 0x08, 0x00),  # }
    (0x08, 0x04, 0x08, 0x10, 0x08),  # ~
]

FONT_5X7 = BitmapFont(
    {chr(0x20 + i): cols for i, cols in enumerate(_5X7_DATA)},
    height=7,
)
FONT_5X7.glyphs["°"] = (0x06, 0x09, 0x09, 0x06)
FONT_5X7.glyphs["→"] = (0x08, 0x08, 0x2A, 0x1C, 0x08)


# Tiny 3x5 font (uppercase only; lowercase maps to uppercase). Great for labels.
FONT_3X5 = BitmapFont.from_rows(
    {
        " ": ".. .. .. .. ..",
        "A": ".#. #.# ### #.# #.#",
        "B": "##. #.# ##. #.# ##.",
        "C": ".## #.. #.. #.. .##",
        "D": "##. #.# #.# #.# ##.",
        "E": "### #.. ##. #.. ###",
        "F": "### #.. ##. #.. #..",
        "G": ".## #.. #.# #.# .##",
        "H": "#.# #.# ### #.# #.#",
        "I": "### .#. .#. .#. ###",
        "J": "..# ..# ..# #.# .#.",
        "K": "#.# #.# ##. #.# #.#",
        "L": "#.. #.. #.. #.. ###",
        "M": "#...# ##.## #.#.# #...# #...#",
        "N": "#..# ##.# #.## #..# #..#",
        "O": ".#. #.# #.# #.# .#.",
        "P": "##. #.# ##. #.. #..",
        "Q": ".#. #.# #.# ##. .##",
        "R": "##. #.# ##. #.# #.#",
        "S": ".## #.. .#. ..# ##.",
        "T": "### .#. .#. .#. .#.",
        "U": "#.# #.# #.# #.# ###",
        "V": "#.# #.# #.# #.# .#.",
        "W": "#...# #...# #.#.# ##.## #...#",
        "X": "#.# #.# .#. #.# #.#",
        "Y": "#.# #.# .#. .#. .#.",
        "Z": "### ..# .#. #.. ###",
        "0": "### #.# #.# #.# ###",
        "1": ".#. ##. .#. .#. ###",
        "2": "##. ..# .#. #.. ###",
        "3": "##. ..# .#. ..# ##.",
        "4": "#.# #.# ### ..# ..#",
        "5": "### #.. ##. ..# ##.",
        "6": ".## #.. ### #.# ###",
        "7": "### ..# .#. .#. .#.",
        "8": "### #.# ### #.# ###",
        "9": "### #.# ### ..# ##.",
        "%": "#.# ..# .#. #.. #.#",
        "°": ".#. #.# .#. ... ...",
        "-": "... ... ### ... ...",
        "+": "... .#. ### .#. ...",
        ".": ". . . . #",
        ":": ". # . # .",
        "!": "# # # . #",
        "'": "# # . . .",
        "/": "..# ..# .#. #.. #..",
        "?": "##. ..# .#. ... .#.",
    },
    height=5,
)


def embolden(font: BitmapFont) -> BitmapFont:
    """Thicken every vertical stroke by one pixel (thin strokes look faint on LEDs).
    Letters get one more blank column between them to make up for it."""
    glyphs = {}
    for ch, cols in font.glyphs.items():
        if not any(cols):
            glyphs[ch] = cols
            continue
        padded = (*cols, 0)
        glyphs[ch] = tuple(c | (padded[i - 1] if i else 0) for i, c in enumerate(padded))
    return BitmapFont(glyphs, font.height, font.fallback, font.cap_top, font.cap_height,
                      font.spacing + 1)


def _ring(font: BitmapFont, size: int) -> tuple[int, ...]:
    """A clean degree sign, size x size, sitting at the top of the capitals."""
    top = font.cap_top
    cols = []
    for x in range(size):
        bits = 0
        for y in range(size):
            edge = x in (0, size - 1) or y in (0, size - 1)
            corner = x in (0, size - 1) and y in (0, size - 1)
            if edge and not corner:
                bits |= 1 << (top + y)
        cols.append(bits)
    return tuple(cols)


# -- The fonts the screens use ---------------------------------------------------
#
#   FONT_TEXT    normal text: 10-pixel capitals, two lines on a 32-pixel panel
#   FONT_MEDIUM  9-pixel capitals: three lines (stocks), or under a banner (RedZone)
#   FONT_BIG     19-pixel numbers that fill the panel (temperature, drive time)
#   FONT_5X7, FONT_3X5   small labels and tags
#
# Use TWO_LINES / THREE_LINES as the y to draw at; capitals are centered in each line.

FONT_TEXT = load_bdf(FONT_DIR / "7x14B.bdf")
FONT_MEDIUM = load_bdf(FONT_DIR / "7x13B.bdf")
FONT_BIG = embolden(load_bdf(FONT_DIR / "texgyre-27.bdf"))
FONT_BIG.glyphs["°"] = _ring(FONT_BIG, 6)  # its own ° turns blobby when thickened


def _glyph(font: BitmapFont, rows: list[str]) -> tuple[int, ...]:
    """Row art ('#' = lit) -> glyph columns, top row at the font's capital line."""
    return tuple(sum(1 << (font.cap_top + y) for y, row in enumerate(rows) if row[x] == "#")
                 for x in range(len(rows[0])))


# The bold font's "@" is a solid blob at this size; an open one reads better (matchups).
FONT_TEXT.glyphs["@"] = _glyph(FONT_TEXT, [
    "..#####..",
    ".#.....#.",
    "#...##..#",
    "#..#..#.#",
    "#.#...#.#",
    "#.#..##.#",
    "#..##.##.",
    "#........",
    ".#.....#.",
    "..#####..",
])

PANEL_H = 32
TWO_LINES = (FONT_TEXT.top_for(0, 16), FONT_TEXT.top_for(16, 16))
THREE_LINES = (FONT_MEDIUM.top_for(1, 9), FONT_MEDIUM.top_for(12, 9), FONT_MEDIUM.top_for(23, 9))
CENTER_Y = FONT_TEXT.top_for(0, PANEL_H)        # one line of FONT_TEXT, vertically centered
BIG_Y = FONT_BIG.top_for(0, PANEL_H)            # FONT_BIG, vertically centered


_TYPOGRAPHY = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                             "—": "-", "–": "-", "…": "...", "™": "", "®": "",
                             "©": ""})


def plain(text: str) -> str:
    """Text the bitmap fonts can draw: curly quotes and dashes made plain, accents
    dropped (Beyoncé -> Beyonce), trademark signs and other symbols removed."""
    text = unicodedata.normalize("NFKD", text.translate(_TYPOGRAPHY))
    return "".join(ch for ch in text if ch in CHARSET or ch == " ").strip()

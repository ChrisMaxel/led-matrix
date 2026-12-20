# Fonts

BDF bitmap fonts, the same format rpi-rgb-led-matrix uses. Copied from
https://github.com/hzeller/rpi-rgb-led-matrix/tree/master/fonts.

| File | Used for | License |
|---|---|---|
| `7x14B.bdf` | Normal text (two 16-pixel lines) | Public domain (X11 misc-fixed) |
| `7x13B.bdf` | Three-line layouts (stocks) and RedZone | Public domain (X11 misc-fixed) |
| `texgyre-27.bdf` | Big numbers (thickened by 1 pixel in `ledmatrix/fonts.py`) | GUST Font License (TeX Gyre Adventor), free to use and share |

To try another font, drop a `.bdf` file here and point `FONT_TEXT`, `FONT_MEDIUM`
or `FONT_BIG` in `ledmatrix/fonts.py` at it. hzeller's repo has many sizes.

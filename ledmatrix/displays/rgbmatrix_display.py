"""Real hardware backend for HUB75 RGB LED panels on a Raspberry Pi.

Requires hzeller's rpi-rgb-led-matrix Python bindings (see README > Raspberry Pi):
    https://github.com/hzeller/rpi-rgb-led-matrix

Run with sudo: the library needs root for precise GPIO timing.
"""

from __future__ import annotations

from ..canvas import Frame
from .base import Display

try:
    from PIL import Image
except ImportError:
    Image = None


class RGBMatrixDisplay(Display):
    def __init__(
        self,
        width: int = 128,
        height: int = 32,
        hardware_mapping: str = "adafruit-hat",
        brightness: int = 70,
        gpio_slowdown: int = 2,
        chain_length: int = 2,
        panel_type: str = "",
    ):
        super().__init__(width, height)
        if width % chain_length:
            raise ValueError("total width must be a multiple of chain_length")
        self.panel_type = panel_type
        self.hardware_mapping = hardware_mapping
        self.brightness = brightness
        self.gpio_slowdown = gpio_slowdown
        self.chain_length = chain_length
        self._matrix = None
        self._offscreen = None

    def open(self) -> None:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions  # imported lazily: Pi only

        options = RGBMatrixOptions()
        options.rows = self.height
        options.cols = self.width // self.chain_length
        options.chain_length = self.chain_length
        options.hardware_mapping = self.hardware_mapping
        options.brightness = max(1, round(self.brightness * self.dim)) if self.dim > 0 else self.brightness
        options.gpio_slowdown = self.gpio_slowdown
        # By default the library switches to the "daemon" user after starting, which
        # would stop the app from saving downloaded logos, headshots and tokens.
        options.drop_privileges = False
        if self.panel_type:
            options.panel_type = self.panel_type
        self._matrix = RGBMatrix(options=options)
        self._offscreen = self._matrix.CreateFrameCanvas()

    def set_dim(self, factor: float) -> None:
        """Dimming: lower the panel's real brightness (0 = off)."""
        super().set_dim(factor)
        if self._matrix is not None and self.dim > 0:
            self._matrix.brightness = max(1, round(self.brightness * self.dim))

    def show(self, frame: Frame) -> None:
        off = self._offscreen
        if self.dim == 0:  # a dim time set to off: keep the panel dark
            off.Clear()
            self._offscreen = self._matrix.SwapOnVSync(off)
            return
        if Image is not None:
            # One SetImage call is far faster than thousands of SetPixel calls from Python.
            off.SetImage(Image.frombytes("RGB", (frame.width, frame.height), bytes(frame.rgb)))
        else:
            rgb = frame.rgb
            for y in range(frame.height):
                for x in range(frame.width):
                    i = (y * frame.width + x) * 3
                    off.SetPixel(x, y, rgb[i], rgb[i + 1], rgb[i + 2])
        self._offscreen = self._matrix.SwapOnVSync(off)

    def close(self) -> None:
        if self._matrix is not None:
            self._matrix.Clear()

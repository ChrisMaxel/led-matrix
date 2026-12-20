"""Display backend interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..canvas import Frame


class Display(ABC):
    """Something that can show a Canvas: a terminal simulator, real LEDs, etc."""

    #: The most frames per second this device can really show (None = no limit).
    #: The app never runs faster than this, so every frame it makes is shown.
    max_fps: float | None = None

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.dim = 1.0   # 1 = normal brightness, 0.2 = 20% of it, 0 = off (dim schedule)

    def set_dim(self, factor: float) -> None:
        """Dimming: show at `factor` of the normal brightness (0 = panel off)."""
        self.dim = max(0.0, min(1.0, factor))

    def open(self) -> None:
        """Prepare the output device. Called once before the first frame."""

    @abstractmethod
    def show(self, frame: Frame) -> None:
        """Push one frame to the device."""

    def close(self) -> None:
        """Release the output device. Always called on exit."""

    def __enter__(self) -> "Display":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

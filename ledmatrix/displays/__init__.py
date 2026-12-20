from .base import Display
from .terminal import TerminalDisplay


def create_display(kind: str, width: int, height: int, **kwargs) -> Display:
    if kind == "terminal":
        return TerminalDisplay(width, height, **kwargs)
    if kind == "rgbmatrix":
        from .rgbmatrix_display import RGBMatrixDisplay

        return RGBMatrixDisplay(width, height, **kwargs)
    raise ValueError(f"unknown display type: {kind!r}")


__all__ = ["Display", "TerminalDisplay", "create_display"]

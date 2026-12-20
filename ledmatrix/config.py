"""Loads config.toml from the project root (or the file named by LEDMATRIX_CONFIG).

config.toml holds your own settings (API keys, addresses, calendars) and is never
uploaded to GitHub. A fresh copy of the code doesn't have one yet: the first load
makes it from config.example.toml.
"""

from __future__ import annotations

import os
import shutil
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PATH = ROOT / "config.example.toml"
CONFIG_PATH = Path(os.environ.get("LEDMATRIX_CONFIG") or ROOT / "config.toml")


def ensure() -> None:
    """Start config.toml from the example if there isn't one yet."""
    if not CONFIG_PATH.exists() and EXAMPLE_PATH.exists():
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXAMPLE_PATH, CONFIG_PATH)


def load(path: Path | None = None) -> dict:
    if path is None:
        ensure()
        path = CONFIG_PATH
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)

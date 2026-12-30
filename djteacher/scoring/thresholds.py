"""Loads thresholds.toml (the only place numeric scoring thresholds live)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Optional

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

Thresholds = SimpleNamespace
DEFAULT_PATH = Path(__file__).with_name("thresholds.toml")


def load_thresholds(path: Optional[str] = None) -> Thresholds:
    with open(path or DEFAULT_PATH, "rb") as f:
        data = tomllib.load(f)
    return SimpleNamespace(**{k: SimpleNamespace(**v) for k, v in data.items()})

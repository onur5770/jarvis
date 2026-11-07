"""config.toml dosyasını okur."""

import tomllib
from pathlib import Path

from . import ROOT


def load(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "config.toml"
    with open(p, "rb") as f:
        return tomllib.load(f)

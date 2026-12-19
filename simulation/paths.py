"""Default locations for local simulation output, independent of the checkout."""

import os
from pathlib import Path


def data_root() -> Path:
    """Resolve the user override without creating anything during plan validation."""
    override = os.environ.get("MINI_FADEC_DATA_DIR")
    return Path(override).expanduser() if override else Path.home() / "Mini-FADEC Data"


def example_plot(filename: str) -> Path:
    path = data_root() / "plots" / "examples" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

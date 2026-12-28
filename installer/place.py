"""Where this Lucy is: a clone, or the prebuilt package. Everything else is the same code in both."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IS_CLONE = (ROOT / "install.py").is_file()
# An update replaces the package, so the modules of the user sit beside it. Git leaves those of a clone alone.
MODULES = ROOT / "modules" if IS_CLONE else Path(os.environ["PIXI_PROJECT_ROOT"], "modules")


def program(name: str) -> list[str]:
    """The command that runs lucyd, lucyctl or lucy-tui: the package holds them, a clone builds them."""
    if not IS_CLONE:
        return [name]
    return ["cargo", "run", "--quiet", "--release", "--manifest-path", str(ROOT / "apps/lucyd/Cargo.toml"),
            "--bin", name, "--"]

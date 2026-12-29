"""Where this Lucy is, and whether it runs from its packages or was compiled whole by install.py."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "modules"
PACKAGES = ROOT / ".lucy" / "packages"


def uses_packages() -> bool:
    return (PACKAGES / "pixi.toml").is_file()


def pixi_run(*options: str) -> list[str]:
    """What runs a command with the packages."""
    return ["pixi", "run", "--quiet", "--locked", "--manifest-path", str(PACKAGES / "pixi.toml"), *options]


def program(name: str) -> list[str]:
    """The command that runs lucyd, lucyctl or lucy-tui."""
    if uses_packages():
        compiled = ROOT / "apps" / "lucyd" / "target" / "release" / (f"{name}.exe" if os.name == "nt" else name)
        return [str(compiled) if compiled.is_file() else name]
    return ["cargo", "run", "--quiet", "--release", "--manifest-path", str(ROOT / "apps/lucyd/Cargo.toml"),
            "--bin", name, "--"]

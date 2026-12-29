"""Where this Lucy is, and whether it runs from its packages or was compiled whole by install.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "modules"
PACKAGES = ROOT / ".lucy" / "packages"
# That of the packages: the computer may have none.
GIT = next((str(path) for path in [Path(sys.prefix, "bin", "git"), Path(sys.prefix, "Library", "bin", "git.exe")] if path.is_file()), "git")


def uses_packages() -> bool:
    return (PACKAGES / "pixi.toml").is_file()


def lucy_bin_dir() -> Path:
    """Where the `lucy` launcher goes: ~/.local/bin, like other per-user CLIs (LUCY_BIN_DIR overrides)."""
    return Path(os.environ.get("LUCY_BIN_DIR") or Path.home() / ".local" / "bin")


def pixi_run(*options: str) -> list[str]:
    """What runs a command with the packages."""
    return ["pixi", "run", "--quiet", "--locked", "--manifest-path", str(PACKAGES / "pixi.toml"), *options]


def program(name: str) -> list[str]:
    """The command that runs lucyd, lucyctl or lucy-tui."""
    if uses_packages():
        compiled = ROOT / "apps" / "lucyd" / "target" / "release" / name
        return [str(compiled) if compiled.is_file() else name]
    return ["cargo", "run", "--quiet", "--release", "--manifest-path", str(ROOT / "apps/lucyd/Cargo.toml"),
            "--bin", name, "--"]

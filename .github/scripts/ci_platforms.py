from __future__ import annotations

from typing import Iterable, List

PLATFORMS = {
    "linux": {"runner": "ubuntu-latest", "pixi_platform": "linux-64"},
    "linux-arm": {"runner": "ubuntu-24.04-arm", "pixi_platform": "linux-aarch64"},
    "macos": {"runner": "macos-latest", "pixi_platform": "osx-arm64"},
    "windows": {"runner": "windows-latest", "pixi_platform": "win-64"},
}
WINDOWS_SUFFIXES = (".ps1", ".bat", ".cmd", ".cs")


def platforms_for(paths: Iterable[str]) -> List[str]:
    windows = any("windows" in p or p.endswith(WINDOWS_SUFFIXES) for p in map(str.lower, paths))
    return ["linux", "windows"] if windows else ["linux"]

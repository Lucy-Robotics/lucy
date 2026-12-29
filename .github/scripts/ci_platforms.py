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
    lowered = [p.lower() for p in paths]
    extra = {
        "macos": any("macos" in p or "darwin" in p for p in lowered),
        "windows": any("windows" in p or p.endswith(WINDOWS_SUFFIXES) for p in lowered),
    }
    return ["linux", *(name for name, touched in extra.items() if touched)]

from __future__ import annotations

from typing import Iterable, List

PLATFORMS = {
    "linux": {"runner": "ubuntu-latest", "pixi_platform": "linux-64"},
    "linux-arm": {"runner": "ubuntu-24.04-arm", "pixi_platform": "linux-aarch64"},
    "macos": {"runner": "macos-latest", "pixi_platform": "osx-arm64"},
    "windows": {"runner": "windows-latest", "pixi_platform": "win-64"},
}
EVERY_PLATFORM_FILES = (
    "pixi.toml", "pixi.lock", "install.py", "Lucy.py", "launch_lucy.sh",
    "control_panel/package.json", "control_panel/vite.config.ts", "control_panel/yarn.lock",
)
EVERY_PLATFORM_DIRS = ("installer/", "launcher/", ".github/")
EVERY_PLATFORM_NAMES = ("module.toml", "CMakeLists.txt", "Cargo.toml", "Cargo.lock", "package.xml")
NATIVE_SUFFIXES = (".c", ".cc", ".cpp", ".h", ".hpp", ".rs")
WINDOWS_SUFFIXES = (".ps1", ".bat", ".cmd", ".cs")


def needs_every_platform(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        path in EVERY_PLATFORM_FILES
        or path.startswith(EVERY_PLATFORM_DIRS)
        or name in EVERY_PLATFORM_NAMES
        or path.endswith(NATIVE_SUFFIXES)
    )


def platforms_for(paths: Iterable[str]) -> List[str]:
    paths = list(paths)
    if any(needs_every_platform(p) for p in paths):
        return list(PLATFORMS)
    lowered = [p.lower() for p in paths]
    extra = {
        "windows": any("windows" in p or p.endswith(WINDOWS_SUFFIXES) for p in lowered),
        "macos": any("macos" in p or "darwin" in p for p in lowered),
    }
    return ["linux", *(name for name, touched in extra.items() if touched)]

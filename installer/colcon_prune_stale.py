#!/usr/bin/env python3
"""Drop build/ and install/ entries that a pull made stale, so colcon build works by itself.

A package that moved keeps a build/<pkg> whose CMakeCache.txt (or symlinks) point at the
old source path, and a renamed or deleted package leaves build/<pkg> and install/<pkg>
behind. Only entries of the workspace's own build/ and install/ are touched.
It then says how many packages colcon builds, which progress.py counts.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root


def colcon_packages(root: Path) -> dict[str, Path]:
    out = subprocess.run([sys.executable, "-m", "colcon", "list"], cwd=root,
                         capture_output=True, text=True, check=True).stdout
    return {name: (root / path).resolve() for name, path, *_ in (l.split("\t") for l in out.splitlines() if l)}


def build_source(build_dir: Path) -> Path | None:
    """The source path this build dir was made from, or None if it does not say."""
    cache = build_dir / "CMakeCache.txt"
    if cache.is_file():
        for line in cache.read_text(errors="replace").splitlines():
            if line.startswith("CMAKE_HOME_DIRECTORY:"):
                return Path(line.split("=", 1)[1]).resolve()
    # ament_python with --symlink-install links build/<pkg>/* into the source dir.
    for entry in build_dir.iterdir():
        if entry.is_symlink():
            return Path(os.readlink(entry)).parent.resolve()
    return None


def stale_entries(root: Path, packages: dict[str, Path]) -> list[Path]:
    stale = []
    build = root / "build"
    for entry in sorted(build.iterdir()) if build.is_dir() else []:
        if not (entry / "colcon_build.rc").is_file():
            continue  # not a colcon package build dir (e.g. the shared cargo target dir)
        source = build_source(entry)
        if entry.name not in packages or (source is not None and source != packages[entry.name]):
            stale.append(entry)

    install = root / "install"
    markers = install / "share" / "colcon-core" / "packages"
    if markers.is_dir():  # --merge-install: one prefix, packages known by their marker file
        for marker in sorted(markers.iterdir()):
            if marker.name not in packages:
                stale += [marker, install / "share" / marker.name, install / "lib" / marker.name,
                          *sorted((install / "share" / "ament_index" / "resource_index").glob(f"*/{marker.name}"))]
    elif install.is_dir():
        stale += [e for e in sorted(install.iterdir())
                  if (e / "share" / "colcon-core" / "packages" / e.name).exists() and e.name not in packages]
    return [p for p in stale if p.exists() or p.is_symlink()]


def to_build(packages: dict[str, Path], defaults: str | None) -> list[str]:
    """Without those that the defaults file of colcon, which is JSON here, leaves out."""
    skipped = json.loads(Path(defaults).read_text(encoding="utf-8"))["build"]["packages-skip"] if defaults else []
    return [name for name in packages if name not in skipped]


def main() -> int:
    packages = colcon_packages(ROOT)
    for path in stale_entries(ROOT, packages):
        print(f"colcon: removing stale {path.relative_to(ROOT)}")
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    print(f"Packages to compile: {len(to_build(packages, os.environ.get('COLCON_DEFAULTS_FILE')))}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

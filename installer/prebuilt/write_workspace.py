#!/usr/bin/env python3
"""Write lucy-prebuilt.tar.gz: the pixi.toml, pixi.lock and launchers that install Lucy from its prebuilt packages.

    pixi run prebuilt-workspace <url>    url: the folder the packages of build/prebuilt/ are downloaded from

Pixi reads each package while it locks, so upload them first.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("workspace.toml")
PACKAGES = ROOT / "build" / "prebuilt"
NO_PLATFORMS = "platforms = []"
LAUNCHERS = ("lucy", "lucy.cmd")
ARCHIVE = "lucy-prebuilt.tar.gz"


def platform_entry(subdir: str) -> str:
    """The repo's own entry for `subdir`: it carries the minimum macOS version."""
    platforms = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["workspace"]["platforms"]
    entry = next(p for p in platforms if p == subdir or isinstance(p, dict) and p["subdir"] == subdir)
    if isinstance(entry, str):
        return json.dumps(entry)
    return "{ " + ", ".join(f"{key} = {json.dumps(value)}" for key, value in entry.items()) + " }"


def sha256(package: Path) -> str:
    with open(package, "rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def render(packages: list[Path], url: str) -> str:
    """The manifest installing each `<subdir>/<package>` on its platform, refused if the download differs."""
    entries = ", ".join(platform_entry(package.parent.name) for package in packages)
    manifest = TEMPLATE.read_text(encoding="utf-8").replace(NO_PLATFORMS, f"platforms = [{entries}]")
    for package in packages:
        manifest += (f"\n[target.{package.parent.name}.dependencies]\n"
                     f'lucy = {{ url = "{url.rstrip("/")}/{package.name}", sha256 = "{sha256(package)}" }}\n')
    return manifest


def pack(folder: Path) -> None:
    with tarfile.open(folder / ARCHIVE, "w:gz") as archive:
        for name in ("pixi.toml", "pixi.lock", *LAUNCHERS):
            archive.add(folder / name, name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    url = parser.parse_args().url
    packages = sorted(PACKAGES.glob("*/lucy-*.conda"))
    if not packages:
        print(f"no package in {PACKAGES}, run: pixi run prebuilt-package", file=sys.stderr)
        return 1
    manifest = PACKAGES / "pixi.toml"
    manifest.write_text(render(packages, url), encoding="utf-8")
    for launcher in LAUNCHERS:
        shutil.copy2(TEMPLATE.with_name(launcher), PACKAGES / launcher)
    subprocess.run(["pixi", "lock", "--manifest-path", str(manifest)], check=True)
    pack(PACKAGES)
    return 0


if __name__ == "__main__":
    sys.exit(main())

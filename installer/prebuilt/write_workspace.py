#!/usr/bin/env python3
"""Write lucy-prebuilt.tar.gz: the pixi.toml, pixi.lock and launchers that install Lucy from its prebuilt packages.

    pixi run prebuilt-workspace <url>    url: the folder the packages of build/prebuilt/ are downloaded from

Pixi reads each package while it locks: it reads those of build/prebuilt/, as a published release accepts no more files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "installer"), str(Path(__file__).parent)]
import module_packages  # noqa: E402
import module_selection  # noqa: E402

TEMPLATE = Path(__file__).with_name("workspace.toml")
PACKAGES = ROOT / "build" / "prebuilt"
NO_PLATFORMS = "platforms = []"
NO_MODULES = "modules = { features = []"
ARCHIVE = "lucy-prebuilt.tar.gz"


def platform_entry(subdir: str) -> str:
    """The repo's own entry for `subdir`: it carries the minimum macOS version."""
    platforms = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))["workspace"]["platforms"]
    entry = next(p for p in platforms if p == subdir or isinstance(p, dict) and p["subdir"] == subdir)
    return inline(entry)


def inline(value: str | dict) -> str:
    if isinstance(value, str):
        return json.dumps(value)
    return "{ " + ", ".join(f"{key} = {json.dumps(item)}" for key, item in value.items()) + " }"


def is_for(target: str, platforms: set[str]) -> bool:
    """Whether a Pixi selector (`linux`, `unix`, `win-64`) picks one of `platforms`: Pixi warns when it does not."""
    return any(platform == target or platform.startswith(f"{target}-") or target == "unix" and not platform.startswith("win-")
               for platform in platforms)


def render_libraries(catalog: dict, platforms: set[str]) -> tuple[list[str], str]:
    """A feature per module that has no package, with what its ROS packages need: `lucy add` compiles them."""
    known = {*module_packages.in_lucy(catalog), *(m["id"] for m in module_packages.packaged(catalog))}
    names, text = [], ""
    for module in (m for m in catalog["modules"] if m["id"] not in known and m["pixi_feature"]):
        pixi = tomllib.loads((ROOT / module["path"] / "module.toml").read_text(encoding="utf-8"))["pixi"]
        names.append(module["id"])
        targets = {f".target.{name}": table for name, table in pixi.get("target", {}).items() if is_for(name, platforms)}
        for target, table in {"": pixi, **targets}.items():
            if table.get("dependencies"):
                text += f"\n[feature.{module['id']}{target}.dependencies]\n" + "".join(
                    f"{name} = {inline(version)}\n" for name, version in table["dependencies"].items())
    return names, text


def sha256(package: Path) -> str:
    with open(package, "rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def dependency(name: str, package: Path, url: str) -> str:
    return f'{name} = {{ url = "{url.rstrip("/")}/{package.name}", sha256 = "{sha256(package)}" }}\n'


def render_modules(packages: list[Path], url: str, catalog: dict) -> tuple[list[str], str]:
    """A feature per module, with the packages of the modules it requires: `lucy add` only names it in `default`."""
    built = [m["id"] for m in module_packages.packaged(catalog)
             if any(package.name.startswith(f"{module_packages.package_name(m['id'])}-") for package in packages)]
    text = ""
    for module in built:
        names = [module_packages.package_name(m) for m in module_packages.with_required(module, catalog)]
        for platform in sorted({package.parent.name for package in packages}):
            text += f"\n[feature.{module}.target.{platform}.dependencies]\n" + "".join(
                dependency(name, package, url) for name in names for package in packages
                if package.parent.name == platform and re.match(rf"{name}-\d", package.name))
    return built, text


def render(packages: list[Path], url: str, modules: list[Path] = (), catalog: dict | None = None) -> str:
    """The manifest installing each `<subdir>/<package>` on its platform, refused if the download differs."""
    entries = ", ".join(platform_entry(package.parent.name) for package in packages)
    manifest = TEMPLATE.read_text(encoding="utf-8").replace(NO_PLATFORMS, f"platforms = [{entries}]")
    for package in packages:
        manifest += f"\n[target.{package.parent.name}.dependencies]\n" + dependency("lucy", package, url)
    catalog = catalog or module_selection.catalog(ROOT)
    built, features = render_modules(modules, url, catalog)
    compiled, libraries = render_libraries(catalog, {package.parent.name for package in packages})
    return manifest.replace(NO_MODULES, NO_MODULES.replace("[]", json.dumps([*built, *compiled, "build"]))) + features + libraries


def local_addresses(text: str, packages: list[Path], url: str) -> str:
    for package in packages:
        text = text.replace(f"{url.rstrip('/')}/{package.name}", package.as_uri())
    return text


def published_addresses(lock: str, packages: list[Path], url: str) -> str:
    """Pixi writes the address of a local package in its lock as a plain path."""
    for package in packages:
        lock = lock.replace(package.as_posix(), f"{url.rstrip('/')}/{package.name}")
    return lock


def pack(folder: Path) -> None:
    with tarfile.open(folder / ARCHIVE, "w:gz") as archive:
        for name in ("pixi.toml", "pixi.lock", "commit"):
            archive.add(folder / name, name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    url = parser.parse_args().url
    built = sorted(PACKAGES.glob("*/lucy-*.conda"))
    packages = [package for package in built if re.match(r"lucy-\d", package.name)]
    if not packages:
        print(f"no package in {PACKAGES}, run: pixi run prebuilt-package", file=sys.stderr)
        return 1
    manifest = PACKAGES / "pixi.toml"
    text = render(packages, url, [p for p in built if p not in packages])
    manifest.write_text(local_addresses(text, built, url), encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    (PACKAGES / "commit").write_text(commit, encoding="utf-8")
    subprocess.run(["pixi", "lock", "--manifest-path", str(manifest)], check=True)
    manifest.write_text(text, encoding="utf-8", newline="\n")
    lock = PACKAGES / "pixi.lock"
    lock.write_text(published_addresses(lock.read_text(encoding="utf-8"), built, url), encoding="utf-8", newline="\n")
    pack(PACKAGES)
    return 0


if __name__ == "__main__":
    sys.exit(main())

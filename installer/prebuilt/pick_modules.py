"""Add or remove modules of the catalog in the prebuilt Lucy. Each is a feature of its pixi.toml, already built.

    pick_modules.py add|remove <module> ...
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import module_selection  # noqa: E402
import place  # noqa: E402
import user_modules  # noqa: E402

FOLDER = place.MODULES.parent
MANIFEST = FOLDER / "pixi.toml"
# install.sh is for Linux and macOS.
FROM_SOURCE = ("https://github.com/Lucy-Robotics/lucy#from-source" if sys.platform == "win32"
               else "lucy install --dev (your modules stay)")


def environments() -> dict:
    return tomllib.loads(MANIFEST.read_text(encoding="utf-8"))["environments"]


def refusal(command: str, name: str, offered: list[str], picked: list[str], installed: list[str]) -> str | None:
    if name in offered:
        if command == "add" or name in picked or name not in installed:
            return None
        return f"cannot remove {name}: another module needs it"
    if name in installed:
        return f"{name} comes with the prebuilt Lucy, which is one block"
    return f"{name} needs the source code of Lucy: {FROM_SOURCE}"


def install(picks: list[str]) -> bool:
    """On a failure, such as no internet, Lucy stays as it was."""
    before = {path: path.read_bytes() for path in (MANIFEST, FOLDER / "pixi.lock")}
    features = [word for pick in picks for word in ("--feature", pick)]
    for command in (["workspace", "environment", "add", "default", *features, "--solve-group", "lucy", "--force"], ["install"]):
        if subprocess.run(["pixi", *command, "--manifest-path", str(MANIFEST)]).returncode:
            for path, content in before.items():
                path.write_bytes(content)
            return False
    return True


def main(command: str, *names: str) -> int:
    catalog = module_selection.catalog(place.ROOT)
    module_selection.resolve(names, catalog)  # Raises on an unknown name.
    declared = environments()
    offered, picked = declared["modules"]["features"], declared["default"].get("features", [])
    installed = module_selection.load(place.ROOT) or []
    refused = [reason for name in names if (reason := refusal(command, name, offered, picked, installed))]
    if refused:
        print(*(f"lucy: {reason}" for reason in refused), sep="\n", file=sys.stderr)
        return 2
    picks = [*picked, *(n for n in names if n not in picked)] if command == "add" else [p for p in picked if p not in names]
    if picks == picked:
        print(f"{', '.join(names)}: {'already' if command == 'add' else 'not'} installed, nothing to do.")
        return 0
    if not install(picks):
        return 1
    user_modules.load()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(*sys.argv[1:]))
    except ValueError as error:
        print(f"lucy: {error}", file=sys.stderr)
        sys.exit(2)

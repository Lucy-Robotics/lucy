"""Rebuild the Control Panel of the package with the addons of the user, whose interface is compiled into it."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import place  # noqa: E402
from user_modules import loaded_folders  # noqa: E402

SOURCES = place.ROOT / "control_panel"
PANEL = place.ROOT / "panel"
BUILT = place.ROOT / ".lucy" / "panel.json"
NODE = ["pixi", "run", "--quiet", "--locked", "--environment", "panel",
        "--manifest-path", str(place.MODULES.parent / "pixi.toml")]
LIBRARIES = "node_modules"


def interfaces() -> list[Path]:
    """Of the loaded addons only: the others are not in a build."""
    return [folder / "panel" for folder in loaded_folders() if (folder / "panel" / "index.tsx").is_file()]


def fingerprint(panels: list[Path]) -> str | None:
    """Changes with any file of these interfaces; None without any, as in the panel Lucy comes with."""
    digest = hashlib.sha256()
    for panel in panels:
        for path in sorted(panel.rglob("*")):
            if path.is_file() and LIBRARIES not in path.parts:
                digest.update(f"{path}\0".encode() + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest() if panels else None


def index_page() -> str:
    """It names the hashed files of the build, so it tells one build from another."""
    return hashlib.sha256((PANEL / "index.html").read_bytes()).hexdigest()


def holds(wanted: str | None) -> bool:
    built = json.loads(BUILT.read_text(encoding="utf-8")) if BUILT.is_file() else None
    # After an update, the panel is the one Lucy comes with again.
    return wanted == (built["interfaces"] if built and built["index"] == index_page() else None)


def run_node(*command: str, cwd: Path) -> None:
    """What it prints only matters when it fails."""
    done = subprocess.run([*NODE, *command], cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if done.returncode:
        print(done.stdout, file=sys.stderr)
        done.check_returncode()


def install_libraries(panels: list[Path]) -> None:
    """The libraries of the panel, and those an addon lists in its own package.json."""
    if not (SOURCES / LIBRARIES).is_dir():
        print("Downloading what builds the Control Panel, only this once.", flush=True)
    run_node("yarn", "install", "--immutable", cwd=SOURCES)
    for panel in panels:
        if (panel / "package.json").is_file():
            run_node("npm", "install", "--no-audit", "--no-fund", cwd=panel)


def replace_panel() -> None:
    old = PANEL.with_name("panel.old")
    shutil.rmtree(old, ignore_errors=True)
    PANEL.rename(old)
    (SOURCES / "dist").rename(PANEL)
    shutil.rmtree(old, ignore_errors=True)


def build() -> bool:
    """Rebuild the panel when an interface changed. When that fails, the panel stays as it was."""
    panels = interfaces()
    wanted = fingerprint(panels)
    if holds(wanted):
        return True
    print("Building the Control Panel with your addons.", flush=True)
    try:
        install_libraries(panels)
        wanted = fingerprint(panels)  # npm writes its lock file next to the addon.
        run_node("yarn", "quickbuild", "--logLevel", "warn", cwd=SOURCES)
    except subprocess.CalledProcessError:
        print("The Control Panel did not build: fix the addon named above. Until then, it stays as it was.",
              file=sys.stderr)
        return False
    replace_panel()
    BUILT.write_text(json.dumps({"interfaces": wanted, "index": index_page()}), encoding="utf-8")
    return True


if __name__ == "__main__":
    sys.exit(0 if build() else 1)

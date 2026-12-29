"""The Control Panel when Lucy runs from its packages: theirs, or one built here once an interface changed."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import module_selection  # noqa: E402
import place  # noqa: E402
from host.unlinked_write import write_text_unlinked  # noqa: E402
from user_modules import loaded_folders, names_of_lucy  # noqa: E402

SOURCES = place.ROOT / "control_panel"
BUILT = place.ROOT / ".lucy" / "panel"
CONTENT = place.ROOT / ".lucy" / "panel.json"
NODE = place.pixi_run("--environment", "panel")
LIBRARIES = "node_modules"
INSTALLED = re.compile(r"<script>globalThis\.LUCY_MODULES=.*?</script>")
OF_THE_PANEL = re.compile(r"control_panel/(?!test/|module\.toml|serve\.py|.*\.md$)|modules/\w+/\w+/panel/(?!test/)")


def interfaces() -> list[Path]:
    """Of the loaded addons of the user only: the others are not in a build."""
    return [folder / "panel" for folder in loaded_folders() if (folder / "panel" / "index.tsx").is_file()]


def fingerprint(changed: list[str]) -> str | None:
    """Changes with any file that is not in the panel of the packages; None without any."""
    files = {place.ROOT / name for name in changed if OF_THE_PANEL.match(name)}
    for panel in interfaces():
        files |= {path for path in panel.rglob("*") if LIBRARIES not in path.parts and path.name != "package-lock.json"}  # npm writes both
    digest = hashlib.sha256((place.PACKAGES / "commit").read_bytes())  # An update changes the rest of the panel.
    for path in sorted(files):
        if not path.is_dir():
            digest.update(f"{path}\0".encode() + hashlib.sha256(path.read_bytes() if path.exists() else b"").digest())
    return digest.hexdigest() if files else None


def folder() -> Path:
    return BUILT if BUILT.is_dir() else Path(os.environ["CONDA_PREFIX"], "Library" if os.name == "nt" else "", "share", "lucy", "panel")


def show_installed_modules() -> None:
    """The panel holds the interface of every module of Lucy: its page says which ones to show."""
    index = folder() / "index.html"
    page = index.read_text(encoding="utf-8")
    script = f"<script>globalThis.LUCY_MODULES={json.dumps(module_selection.load(place.ROOT) or [])}</script>"
    shown = INSTALLED.sub("", page).replace("<head>", f"<head>{script}", 1)
    if shown != page:
        write_text_unlinked(index, shown)


def run_node(*command: str, cwd: Path) -> None:
    """What it prints only matters when it fails."""
    modules = ",".join([*names_of_lucy(), *(folder.name for folder in loaded_folders())])
    done = subprocess.run([*NODE, *command], cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          env={**os.environ, "LUCY_PANEL_MODULES": modules})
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


def build(wanted: str | None) -> bool:
    """Build the panel when an interface changed. When that fails, it stays as it was."""
    built = json.loads(CONTENT.read_text(encoding="utf-8")) if CONTENT.is_file() and BUILT.is_dir() else None
    if wanted == built:
        return True
    if wanted:
        print("Building the Control Panel with your changes.", flush=True)
        try:
            install_libraries(interfaces())
            run_node("yarn", "quickbuild", "--logLevel", "warn", cwd=SOURCES)
        except subprocess.CalledProcessError:
            print("The Control Panel did not build: fix the file named above. Until then, it stays as it was.",
                  file=sys.stderr)
            return False
    shutil.rmtree(BUILT, ignore_errors=True)
    if wanted:
        (SOURCES / "dist").rename(BUILT)
    CONTENT.write_text(json.dumps(wanted), encoding="utf-8")
    return True

#!/usr/bin/env python3
"""The clone's `local` Pixi environment: exactly the selected modules' features.

Pixi only reads environments from pixi.toml, so install.py adds a `local` line to this clone's
pixi.toml (and relocks) when no generated environment fits the selection. An update puts the
tracked pixi.toml and pixi.lock back first, so `git pull --ff-only` works, then install.py
adds the line again. Runs on the host Python, stdlib only.

    python installer/local_environment.py restore    put back the tracked pixi.toml and pixi.lock
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, List

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "pixi.toml"
END = "# <<< generated"
LOCAL_LINE = re.compile(r"^local = .*\n", re.MULTILINE)


def manifest_line(features: List[str]) -> str:
    return f'local = {{ features = {json.dumps(features)}, solve-group = "lucy" }}\n'


def ensure(root: Path, features: List[str]) -> bool:
    """Write the `local` line for `features`; True when pixi.toml changed and needs a relock."""
    path = Path(root) / MANIFEST
    text = path.read_text(encoding="utf-8")
    line = manifest_line(features)
    if line in text:
        return False
    path.write_text(LOCAL_LINE.sub("", text).replace(END, line + END, 1), encoding="utf-8")
    return True


def is_only_edit(root: Path) -> bool:
    """Whether the `local` line is all that changed in the pixi.toml of this clone."""
    text = (Path(root) / MANIFEST).read_text(encoding="utf-8")
    tracked = LOCAL_LINE.sub("", text)
    return tracked != text and tracked == committed(root, MANIFEST)


def restore(root: Path, run: Callable = subprocess.call) -> bool:
    """Put back the tracked pixi.toml and pixi.lock of a git clone whose only manifest edit is the `local` line.

    Fetches first: offline, the clone keeps its `local` environment and still starts."""
    root = Path(root)
    if not (root / ".git").exists() or not (root / MANIFEST).is_file():
        return False
    if not is_only_edit(root) or run(["git", "fetch"], cwd=str(root)) != 0:
        return False
    return run(["git", "checkout", "--", MANIFEST, "pixi.lock"], cwd=str(root)) == 0


def committed(root: Path, name: str) -> str:
    return subprocess.run(["git", "show", f"HEAD:{name}"], cwd=str(root), capture_output=True,
                          encoding="utf-8").stdout


if __name__ == "__main__":
    if sys.argv[1:] != ["restore"]:
        sys.exit(__doc__)
    restore(ROOT)

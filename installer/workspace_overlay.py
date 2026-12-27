from __future__ import annotations

import re
from pathlib import Path

SETUP_SCRIPTS = ("setup.sh", "setup.bash", "setup.zsh", "setup.ps1")
PIXI_ENV = re.compile(r"\.pixi[\\/]envs[\\/]([\w.-]+)")
BUILT_IN = Path("build") / "pixi_environment.txt"


def built_in_another_env(root: Path, env: str) -> bool:
    note = Path(root) / BUILT_IN
    if note.is_file():
        return note.read_text(encoding="utf-8").strip() != env
    traces = [Path(root) / "install" / name for name in SETUP_SCRIPTS]
    traces += (Path(root) / "build").glob("*/CMakeCache.txt")
    return any(set(PIXI_ENV.findall(trace.read_text(errors="replace"))) - {env}
               for trace in traces if trace.is_file())


def note_build_env(root: Path, env: str) -> None:
    note = Path(root) / BUILT_IN
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(env + "\n", encoding="utf-8")


def drop_foreign_overlay(root: Path, env: str) -> list[Path]:
    dropped = []
    for name in SETUP_SCRIPTS:
        script = Path(root) / "install" / name
        if script.is_file() and set(PIXI_ENV.findall(script.read_text(errors="replace"))) - {env}:
            script.unlink()
            dropped.append(script)
    return dropped

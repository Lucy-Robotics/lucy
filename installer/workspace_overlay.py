from __future__ import annotations

import re
from pathlib import Path

SETUP_SCRIPTS = ("setup.sh", "setup.bash", "setup.zsh", "setup.ps1")
PIXI_ENV = re.compile(r"\.pixi[\\/]envs[\\/]([\w.-]+)")


def drop_foreign_overlay(root: Path, env: str) -> list[Path]:
    dropped = []
    for name in SETUP_SCRIPTS:
        script = Path(root) / "install" / name
        if script.is_file() and set(PIXI_ENV.findall(script.read_text(errors="replace"))) - {env}:
            script.unlink()
            dropped.append(script)
    return dropped

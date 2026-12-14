"""Move the user's launcher files out of workspace/config, where clones before launcher/ kept them."""

from __future__ import annotations

from pathlib import Path

LEGACY_DIR = Path("workspace") / "config"
CONFIG_DIR = Path("launcher") / "config"
USER_FILES = ("launcher_config.json.local", "install.profile.json")


def move_legacy_config(root: Path) -> list[Path]:
    moved = []
    for name in USER_FILES:
        old, new = root / LEGACY_DIR / name, root / CONFIG_DIR / name
        if old.is_file() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.replace(new)
            moved.append(new)
    return moved

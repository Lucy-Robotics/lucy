# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import time

WINDOWS_ATTEMPTS = 20
WINDOWS_WAIT_S = 0.05


def replace_file(tmp: str | Path, target: Path) -> None:
    # Windows refuses to replace a file another process is reading or replacing.
    for _ in range(WINDOWS_ATTEMPTS - 1 if sys.platform == "win32" else 0):
        try:
            return os.replace(tmp, target)
        except PermissionError:
            time.sleep(WINDOWS_WAIT_S)
    os.replace(tmp, target)


def atomic_write_text(target: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        replace_file(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

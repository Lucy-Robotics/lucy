# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import tty


@contextmanager
def plugged_in(folder: Path, serial_number: str) -> Iterator[int]:
    arm_end, lucy_end = os.openpty()
    tty.setraw(lucy_end)
    port = folder / "port"
    folder.mkdir(parents=True, exist_ok=True)
    port.unlink(missing_ok=True)
    port.with_suffix(".serial").write_text(serial_number, encoding="utf-8")
    port.symlink_to(os.ttyname(lucy_end))
    try:
        yield arm_end
    finally:
        port.unlink()
        os.close(lucy_end)
        os.close(arm_end)

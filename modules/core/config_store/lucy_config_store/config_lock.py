# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from lucy_config_generator.file_lock import try_locked

CONFIG_LOCK_FILE = ".config.lock"
CONFIG_BUSY = (
    "the robot configuration is in use by a pipeline run or another change: "
    "try again when it is done"
)


@contextmanager
def configuration_lock(config_dir: Path) -> Iterator[None]:
    config_dir = config_dir.resolve()
    config_dir.mkdir(parents=True, exist_ok=True)
    with try_locked(config_dir / CONFIG_LOCK_FILE, CONFIG_BUSY):
        yield

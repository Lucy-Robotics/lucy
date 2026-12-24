# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

import yaml

from .atomic_write import atomic_write_text
from .robot_paths import load_robot_launch_defaults

FAST_FILE = "fast"


def normal_rate_hz(robot_root: Path) -> int | None:
    value = load_robot_launch_defaults(robot_root).get("normal_rate_hz")
    return int(value) if value else None


def is_fast(run_dir: Path) -> bool:
    return (run_dir / FAST_FILE).is_file()


def set_fast(run_dir: Path, fast: bool) -> None:
    if fast:
        (run_dir / FAST_FILE).touch()
    else:
        (run_dir / FAST_FILE).unlink(missing_ok=True)


def read_rate_hz(controllers_yaml: Path) -> int:
    data = yaml.safe_load(controllers_yaml.read_text(encoding="utf-8"))
    return int(data["controller_manager"]["ros__parameters"]["update_rate"])


def write_controllers(source: Path, target: Path, rate_hz: int | None) -> None:
    text = source.read_text(encoding="utf-8")
    if rate_hz is not None:
        data = yaml.safe_load(text)
        data["controller_manager"]["ros__parameters"]["update_rate"] = rate_hz
        text = yaml.safe_dump(data, sort_keys=False)
    atomic_write_text(target, text)

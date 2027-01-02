# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil

import yaml

from ..definition import seeded_text
from ..physical_limits import PHYSICAL_LIMIT_KEYS
from ..root_blocks import set_root_block


def uncalibrated_definition(fixtures: Path) -> str:
    data = yaml.safe_load((fixtures / "test_mapping.yaml").read_text(encoding="utf-8"))
    for actuator in data["actuators"]:
        for key in PHYSICAL_LIMIT_KEYS:
            actuator.pop(key, None)
    return yaml.safe_dump(data, sort_keys=False)


def write_robot_package(folder: Path, fixtures: Path) -> tuple[Path, Path]:
    root, config_dir = folder / "pkg", folder / "hardware"
    urdf = root / "description" / "urdf" / "robot.urdf.xacro"
    definition = root / "config" / "robot_definition.yaml"
    for directory in (urdf.parent, definition.parent, config_dir):
        directory.mkdir(parents=True)
    shutil.copy(fixtures / "test_robot.urdf.xacro", urdf)
    text = uncalibrated_definition(fixtures)
    definition.write_text(text, encoding="utf-8")
    active = set_root_block(seeded_text("pkg", text), "meta", {"name": "default"})
    (config_dir / "active.yaml").write_text(active, encoding="utf-8")
    return config_dir, root


def folder_state(folder: Path) -> dict[str, tuple[int, str]]:
    return {
        path.name: (path.stat().st_mtime_ns, path.read_text(encoding="utf-8"))
        for path in folder.iterdir()
        if path.name not in (".lock", "source.yaml")
    }

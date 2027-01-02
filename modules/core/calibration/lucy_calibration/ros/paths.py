# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory


def resolve_robot_root(robot_package: str) -> Path:
    # A robot in the workspace of lucyd needs no ROS package.
    workspace = Path(os.environ.get("LUCY_WORKSPACE") or Path.cwd())
    candidate = workspace / "modules" / "robots" / robot_package
    if candidate.is_dir():
        return candidate

    share_dir = Path(get_package_share_directory(robot_package))
    for p in share_dir.parents:
        if p.name == "install":
            src_candidate = p.parent / "modules" / "robots" / robot_package
            if src_candidate.is_dir():
                return src_candidate
    return share_dir

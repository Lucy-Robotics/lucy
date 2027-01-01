#!/usr/bin/env python3
# Copyright 2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Start the Universal API (lucy_api), the stack's web gateway, on a port each instance owns."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from ament_index_python.packages import get_package_prefix
from ament_index_python.packages import PackageNotFoundError
from launch.actions import LogInfo
from launch.actions import Shutdown
from launch_ros.actions import Node

DEFAULT_API_PORT = 9180


def lucy_api_port(environ) -> int:
    explicit = environ.get("PORT_API", "").strip()
    return int(explicit) if explicit else DEFAULT_API_PORT


def lucy_api_executable() -> Path | None:
    try:
        prefix = Path(get_package_prefix("lucy_api"))
    except PackageNotFoundError:
        return None
    name = "lucy-api.exe" if sys.platform == "win32" else "lucy-api"
    executable = prefix / "lib" / "lucy_api" / name
    return executable if executable.exists() else None


def start_lucy_api(_context):
    executable = lucy_api_executable()
    if executable is None:
        return [LogInfo(msg="lucy_api: not installed, rebuild with pixi run ros-build")]
    port = lucy_api_port(os.environ)
    # The panel's port may belong to another Lucy: its page would then drive that one's robot.
    serves_panel = "LUCY_PANEL_DIR" in os.environ
    return [
        LogInfo(msg=f"lucy_api: listening on 127.0.0.1:{port}"),
        Node(
            package="lucy_api",
            executable=executable.name,
            output="screen",
            additional_env={"PORT_API": str(port)},
            on_exit=Shutdown(reason="lucy_api stopped") if serves_panel else None,
        ),
        Node(package="lucy_planner", executable="lucy-planner", output="screen"),
    ]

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

"""Start the Universal API (lucy_api) beside rosbridge, on a port each instance owns."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ament_index_python.packages import get_package_prefix
from ament_index_python.packages import PackageNotFoundError
from launch.actions import LogInfo
from launch_ros.actions import Node

API_PORT_OFFSET = 90
DEFAULT_ROSBRIDGE_PORT = 9090


def lucy_api_port(environ) -> int:
    explicit = environ.get("LUCY_API_PORT", "").strip()
    if explicit:
        return int(explicit)
    rosbridge = environ.get("PORT_ROSBRIDGE", "").strip()
    return (int(rosbridge) if rosbridge else DEFAULT_ROSBRIDGE_PORT) + API_PORT_OFFSET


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
        return [LogInfo(msg="lucy_api: not installed, the Universal API is off")]
    port = lucy_api_port(os.environ)
    return [
        LogInfo(msg=f"lucy_api: listening on 127.0.0.1:{port}"),
        Node(
            package="lucy_api",
            executable=executable.name,
            output="screen",
            additional_env={"LUCY_API_PORT": str(port)},
        ),
    ]

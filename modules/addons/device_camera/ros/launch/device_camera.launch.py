# Copyright 2026-2027 Lucy Robotics Team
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

import sys

from launch import LaunchDescription
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def system_camera(platform=sys.platform):
    return "/dev/video0" if platform.startswith("linux") else "0"


def generate_launch_description():
    return LaunchDescription(
        [
            Node(
                package="camera_ros",
                executable="camera_publisher.py",
                name="device_camera",
                output="screen",
                parameters=[
                    {"device": ParameterValue(system_camera(), value_type=str)}
                ],
                remappings=[("ext_camera/jpg", "/device_camera/jpg")],
            )
        ]
    )

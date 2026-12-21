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

from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node

CONFIG = Path(__file__).resolve().parents[1] / "config"


def _node(package: str, executable: str, config: str, **options) -> Node:
    return Node(
        package=package,
        executable=executable,
        output="screen",
        parameters=[str(CONFIG / config)],
        **options,
    )


def generate_launch_description():
    return LaunchDescription(
        [
            _node("ackermann_mux", "ackermann_mux", "mux.yaml"),
            _node("vesc_ackermann", "ackermann_to_vesc_node", "vesc.yaml"),
            # It dies when the VESC's USB link drops, even for a second.
            _node(
                "vesc_driver",
                "vesc_driver_node",
                "vesc.yaml",
                respawn=True,
                respawn_delay=1.0,
            ),
            _node("vesc_ackermann", "vesc_to_odom_node", "vesc.yaml"),
            _node("robocar_urdf", "robocar_joint_states.py", "vesc.yaml"),
        ]
    )

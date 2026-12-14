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

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from test_xacro_smoke import _robot_paths
from xacro_helper import run_xacro


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _apply(m, v):
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def _rotation(axis, angle):
    x, y, z = axis
    c, s, t = math.cos(angle), math.sin(angle), 1 - math.cos(angle)
    return [
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
    ]


def _rpy(roll, pitch, yaw):
    tilt = _matmul(_rotation((0, 1, 0), pitch), _rotation((1, 0, 0), roll))
    return _matmul(_rotation((0, 0, 1), yaw), tilt)


def _default_positions(robot: ET.Element) -> dict[str, float]:
    positions = {}
    for joint in robot.iter("joint"):
        params = {p.get("name"): p.text for p in joint.findall("param")}
        if "default" in params:
            servo = float(params["default"]) - float(params["offset"])
            gain = float(params["direction"]) * float(params["scale"])
            positions[joint.get("name")] = servo * gain
    return positions


def _position(robot: ET.Element, link: str, q: dict[str, float]):
    by_child = {j.find("child").get("link"): j for j in robot.findall("joint")}
    chain = []
    while link in by_child:
        chain.append(by_child[link])
        link = by_child[link].find("parent").get("link")
    rotation, position = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0.0, 0.0, 0.0]
    for joint in reversed(chain):
        origin = joint.find("origin")
        xyz = [float(v) for v in origin.get("xyz", "0 0 0").split()]
        offset = _apply(rotation, xyz)
        position = [p + o for p, o in zip(position, offset)]
        rotation = _matmul(rotation, _rpy(*[float(v) for v in origin.get("rpy", "0 0 0").split()]))
        if joint.get("type") == "revolute":
            axis = [float(v) for v in joint.find("axis").get("xyz").split()]
            rotation = _matmul(rotation, _rotation(axis, q.get(joint.get("name"), 0.0)))
    return position


def expanded_mock_robot(generated) -> ET.Element:
    _, files = generated
    urdf, base = _robot_paths()
    expanded = run_xacro([
        str(urdf), f"base_path:={base}", f"controller_config:={files.controllers_yaml}",
        f"ros2_control_dir:={files.ros2_control_dir}",
        f"ros2_control_file:={files.ros2_control_xacro.name}",
        "use_gazebo_sim:=false", "use_mock_hardware:=true",
    ])
    assert expanded.returncode == 0, expanded.stderr
    return ET.fromstring(expanded.stdout)


def test_the_mock_robot_starts_standing_on_its_soles(generated):
    robot = expanded_mock_robot(generated)
    q = _default_positions(robot)
    pelvis = _position(robot, "pelvis", q)
    for side in ("l", "r"):
        sole = _position(robot, f"{side}_leg_sole", q)
        assert abs(sole[2]) < 0.01, f"{side} sole {sole[2]:.3f} m off the ground"
        behind = sole[0] - pelvis[0]
        assert abs(behind) < 0.08, f"{side} sole {behind:+.3f} m from under the pelvis"

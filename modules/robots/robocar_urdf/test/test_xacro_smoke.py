# Copyright 2025-2027 Lucy Robotics Team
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
import xml.etree.ElementTree as ET

import pytest

from xacro_helper import run_xacro

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def robot():
    urdf = ROOT / "description" / "urdf" / "robot.urdf.xacro"
    r = run_xacro([str(urdf), f"base_path:={ROOT / 'description'}"])
    assert r.returncode == 0, r.stderr + r.stdout
    return ET.fromstring(r.stdout)


def test_xacro_expands_robocar_frames(robot):
    links = {link.get("name") for link in robot.iter("link")}
    for name in (
        "base_link",
        "chassis",
        "laser",
        "front_left",
        "front_right",
        "rear_left",
        "rear_right",
    ):
        assert name in links, f"missing link {name}"


def test_laser_joint_origin(robot):
    joint = next(
        j for j in robot.iter("joint") if j.get("name") == "base_link_to_laser"
    )
    assert joint.find("origin").get("xyz") == "0.3625 0 0.24"

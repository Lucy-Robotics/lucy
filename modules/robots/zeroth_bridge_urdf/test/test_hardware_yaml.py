# Copyright 2025 Lucy Robotics Team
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
import yaml

from test_xacro_smoke import _package_root, _xacro

DEFINITION = Path(__file__).resolve().parents[1] / "config" / "robot_definition.yaml"


@pytest.fixture(scope="module")
def hardware() -> dict:
    return yaml.safe_load(DEFINITION.read_text())


@pytest.fixture(scope="module")
def revolute_joints() -> dict:
    r = _xacro(_package_root(), "use_gazebo_sim:=false")
    assert r.returncode == 0, r.stderr + r.stdout
    joints = ET.fromstring(r.stdout).findall("joint")
    return {j.get("name"): j for j in joints if j.get("type") == "revolute"}


def test_every_actuator_urdf_joint_is_a_revolute_urdf_joint(hardware, revolute_joints):
    names = [a["urdf_joint"] for a in hardware["actuators"]]
    assert set(names) <= set(revolute_joints)


def test_every_revolute_urdf_joint_has_exactly_one_actuator(hardware, revolute_joints):
    names = [a["urdf_joint"] for a in hardware["actuators"]]
    for joint in revolute_joints:
        assert names.count(joint) == 1, joint


def test_robot_definition_passes_schema_validation(hardware):
    schema = pytest.importorskip("lucy_config_generator.schema")
    schema.validate_hardware_yaml(hardware)


def test_hip_pitch_and_knee_use_the_55nm_class_and_arms_the_10nm_class(revolute_joints):
    efforts = {name: float(j.find("limit").get("effort")) for name, j in revolute_joints.items()}
    for side in ("left", "right"):
        assert efforts[f"{side}_hip_pitch"] == efforts[f"{side}_knee_pitch"] == 55
        assert efforts[f"{side}_elbow_pitch"] == efforts[f"{side}_shoulder_yaw"] == 10
        assert efforts[f"{side}_ankle_roll"] == 25

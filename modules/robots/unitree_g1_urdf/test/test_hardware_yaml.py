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
    r = _xacro(_package_root())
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


def test_every_joint_resists_the_motion_when_its_motor_is_released(revolute_joints):
    for name, joint in revolute_joints.items():
        dynamics = joint.find("dynamics")
        assert dynamics is not None, name
        assert float(dynamics.get("damping")) > 0, name
        assert float(dynamics.get("friction")) > 0, name


def test_robot_definition_passes_schema_validation(hardware):
    schema = pytest.importorskip("lucy_config_generator.schema")
    schema.validate_hardware_yaml(hardware)

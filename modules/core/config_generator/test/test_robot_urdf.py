# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_config_generator.robot_urdf import write_urdf
from lucy_config_generator.robot_urdf import xacro_arguments
from lucy_config_generator.stack_inputs import StackInputs


def _inputs() -> StackInputs:
    return StackInputs(
        Path("/gen/controllers.yaml"),
        "/gen/ros2_control.xacro",
        ("limits:=/gen/l.yaml",),
    )


def test_emulator_backend_selects_mock_hardware(tmp_path):
    args = xacro_arguments(tmp_path, "emulator", _inputs())
    assert "use_mock_hardware:=true" in args


def test_hardware_backend_leaves_mock_hardware_out(tmp_path):
    args = xacro_arguments(tmp_path, "hardware", _inputs())
    assert "use_mock_hardware:=false" in args


def test_a_simulator_gets_the_meshes_it_can_read(tmp_path):
    args = xacro_arguments(tmp_path, "hardware", _inputs(), Path("/cache/meshes"))
    assert args[0] == "base_path:=/cache/meshes"


def test_arguments_carry_the_generated_controller_and_xacro_inputs(tmp_path):
    args = xacro_arguments(tmp_path, "emulator", _inputs())
    assert "controller_config:=/gen/controllers.yaml" in args
    assert "ros2_control_file:=/gen/ros2_control.xacro" in args
    assert args[-2:] == [
        "limits:=/gen/l.yaml",
        "ros2_control_file:=/gen/ros2_control.xacro",
    ]


def test_two_robots_whose_descriptions_share_a_name_get_their_own(tmp_path):
    names = []
    for folder in ("inmoov_urdf", "inmoov_i2_urdf"):
        description = tmp_path / folder / "description/urdf/robot.urdf.xacro"
        description.parent.mkdir(parents=True)
        description.write_text('<robot name="r6bot"><link name="head"/></robot>')
        output = tmp_path / f"{folder}.urdf"
        write_urdf(tmp_path / folder, [], output)
        robot = ET.parse(output).getroot()
        assert [link.get("name") for link in robot] == ["head"]
        names.append(robot.get("name"))
    assert names == ["inmoov_urdf", "inmoov_i2_urdf"]

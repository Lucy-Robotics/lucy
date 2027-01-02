# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
from pathlib import PureWindowsPath
import xml.etree.ElementTree as ET

from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.robot_urdf import run_xacro
from lucy_config_generator.robot_urdf import write_urdf
from lucy_config_generator.robot_urdf import xacro_arguments
import pytest


def _generated() -> PublishedFiles:
    folder = Path("/gen")
    limits = folder / "joint_limits.yaml"
    return PublishedFiles(folder, folder / "source.yaml", limits, stamp="")


def test_a_simulator_gets_the_meshes_it_can_read(tmp_path):
    args = xacro_arguments(tmp_path, _generated(), "some.xacro", Path("/cache/meshes"))
    assert args[0] == "base_path:=/cache/meshes"


def test_arguments_carry_the_files_of_the_backend(tmp_path):
    args = xacro_arguments(tmp_path, _generated(), "some.xacro")
    assert "controller_config:=/gen/controllers.yaml" in args
    assert args[-3:] == [
        f"ros2_control_dir:={_generated().folder.as_posix()}",
        "ros2_control_file:=some.xacro",
        "joint_limits_file:=/gen/joint_limits.yaml",
    ]


def test_paths_have_no_backslash_for_the_xacro_python_expression(tmp_path):
    folder = PureWindowsPath(r"C:\Users\lucy\generated")
    generated = PublishedFiles(
        folder, folder / "source.yaml", folder / "joint_limits.yaml", stamp=""
    )
    args = xacro_arguments(tmp_path, generated, "some.xacro")
    assert not [arg for arg in args[1:] if "\\" in arg]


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


def test_a_xacro_failure_says_why(tmp_path):
    xacro = tmp_path / "robot.xacro"
    xacro.write_text("<robot name='$(arg missing_one)'/>", encoding="utf-8")
    with pytest.raises(RuntimeError, match="(?s)robot.xacro.*missing_one"):
        run_xacro([str(xacro)], tmp_path / "robot.urdf")

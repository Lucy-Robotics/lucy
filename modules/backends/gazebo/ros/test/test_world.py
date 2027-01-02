# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_gazebo.robot import load_robot_gazebo
from lucy_gazebo.robot import RobotNotSimulated
from lucy_gazebo.world import main
import pytest

WORLDS = sorted((Path(__file__).resolve().parents[2] / "worlds").glob("*.sdf"))
BULLET = "gz-physics-bullet-featherstone-plugin"


@pytest.fixture
def robot_root(tmp_path):
    root = tmp_path / "arm_urdf"
    (root / "gazebo").mkdir(parents=True)
    (root / "gazebo" / "physics.xacro").write_text("<robot/>", encoding="utf-8")
    return root


def settings(robot_root, text):
    (robot_root / "gazebo" / "gazebo.yaml").write_text(text, encoding="utf-8")


def rendered(world, robot_root, tmp_path):
    assert main([str(world), str(robot_root), str(tmp_path / "run")]) == 0
    return ET.parse(tmp_path / "run" / "world.sdf").getroot()


@pytest.mark.parametrize("world", WORLDS, ids=lambda path: path.stem)
def test_every_world_takes_the_camera_and_the_engine_of_the_robot(
    world, robot_root, tmp_path
):
    settings(
        robot_root, f"camera_pose: [1, 0, 2.5, 0, 0.3, 3]\nphysics_engine: {BULLET}\n"
    )
    root = rendered(world, robot_root, tmp_path)
    # The units and the bridge address the world by this name.
    assert root.find("world").get("name") == "default"
    assert root.find("./world/model[@name='camera']/pose").text == "1 0 2.5 0 0.3 3"
    assert root.find("./world/gui//camera_pose").text == "1 0 2.5 0 0.3 3"
    assert [engine.text for engine in root.iter("filename")] == [BULLET]


def test_the_engine_is_the_default_one_unless_the_robot_names_another(
    robot_root, tmp_path
):
    settings(robot_root, "camera_pose: [0, 0, 0, 0, 0, 0]\n")
    assert rendered(WORLDS[0], robot_root, tmp_path).find("./world/plugin/engine") is None


def test_only_the_cube_world_has_a_cube():
    with_cube = [
        path.stem
        for path in WORLDS
        if ET.parse(path).find("./world/model[@name='cube']") is not None
    ]
    assert with_cube == ["cube"]


def test_a_robot_without_a_gazebo_folder_is_refused_with_the_missing_files(
    tmp_path, capsys
):
    (tmp_path / "robocar_urdf").mkdir()
    arguments = [str(WORLDS[0]), str(tmp_path / "robocar_urdf"), str(tmp_path / "run")]
    assert main(arguments) == 1
    message = capsys.readouterr().err
    assert "robocar_urdf cannot run in Gazebo" in message
    assert "physics.xacro and gazebo.yaml" in message
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize("text", ["", "camera_pose: [0, 0, 1]\n", "camera_pose: up\n"])
def test_a_camera_without_a_full_pose_is_refused(robot_root, text):
    settings(robot_root, text)
    with pytest.raises(RobotNotSimulated, match="camera_pose"):
        load_robot_gazebo(robot_root)

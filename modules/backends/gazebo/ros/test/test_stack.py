# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_gazebo import stack
import pytest
import yaml

ROBOTS = sorted(
    folder.parent
    for folder in Path(__file__).resolve().parents[4].glob("robots/*/gazebo")
)


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(stack, "ensure_sim_meshes", lambda *_args: None)


@pytest.mark.parametrize("robot_root", ROBOTS, ids=lambda path: path.name)
def test_a_robot_of_the_repo_gets_a_complete_run_folder(robot_root, tmp_path):
    run_dir = tmp_path / "run"
    assert stack.main([str(robot_root), str(run_dir)]) == 0

    urdf = ET.parse(run_dir / "robot.urdf").getroot()
    hardware = [plugin.text for plugin in urdf.findall("./ros2_control/hardware/plugin")]
    assert set(hardware) == {"gz_ros2_control/GazeboSimSystem"}
    plugins = [plugin.get("filename") for plugin in urdf.findall("./gazebo/plugin")]
    assert any("gz_ros2_control" in name for name in plugins)
    parameters = [node.text for node in urdf.iter("parameters")]
    assert parameters == [(run_dir / "controllers.yaml").as_posix()]

    rsp = yaml.safe_load((run_dir / "rsp.yaml").read_text(encoding="utf-8"))
    assert rsp["robot_state_publisher"]["ros__parameters"]["use_sim_time"] is True
    bridge = yaml.safe_load((run_dir / "gazebo_bridge.yaml").read_text("utf-8"))
    assert "/clock" in [entry["ros_topic_name"] for entry in bridge]
    assert isinstance(yaml.safe_load((run_dir / "cameras.yaml").read_text("utf-8")), list)


def test_a_robot_without_a_gazebo_folder_writes_nothing(tmp_path, capsys):
    robot_root = tmp_path / "robocar_urdf"
    robot_root.mkdir()
    assert stack.main([str(robot_root), str(tmp_path / "run")]) == 1
    assert "robocar_urdf cannot run in Gazebo" in capsys.readouterr().err
    assert not (tmp_path / "run").exists()

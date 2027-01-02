# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

from lucy_config_generator.definition import seeded_text
from lucy_gazebo import generated
from lucy_gazebo import stack
import pytest
import yaml

ROBOTS = sorted(
    folder.parent
    for folder in Path(__file__).resolve().parents[4].glob("robots/*/gazebo")
)

SO_ARM101 = Path(__file__).resolve().parents[4] / "robots" / "so_arm101_urdf"


@pytest.mark.parametrize("robot_root", ROBOTS, ids=lambda path: path.name)
def test_a_robot_of_the_repo_gets_a_complete_run_folder(robot_root, tmp_path):
    run_dir = tmp_path / "run"
    assert stack.main([str(robot_root), str(run_dir)]) == 0

    urdf = ET.parse(run_dir / "robot.urdf").getroot()
    hardware = [
        plugin.text for plugin in urdf.findall("./ros2_control/hardware/plugin")
    ]
    assert set(hardware) == {"gz_ros2_control/GazeboSimSystem"}
    plugins = [plugin.get("filename") for plugin in urdf.findall("./gazebo/plugin")]
    assert any("gz_ros2_control" in name for name in plugins)
    parameters = [node.text for node in urdf.iter("parameters")]
    assert parameters == [(run_dir / "controllers.yaml").as_posix()]

    rsp = yaml.safe_load((run_dir / "rsp.yaml").read_text(encoding="utf-8"))
    assert rsp["robot_state_publisher"]["ros__parameters"]["use_sim_time"] is True
    bridge = yaml.safe_load((run_dir / "gazebo_bridge.yaml").read_text("utf-8"))
    assert "/clock" in [entry["ros_topic_name"] for entry in bridge]
    assert isinstance(
        yaml.safe_load((run_dir / "cameras.yaml").read_text("utf-8")), list
    )


def test_a_robot_without_a_gazebo_folder_writes_nothing(tmp_path, capsys):
    robot_root = SO_ARM101.with_name("robocar_urdf")
    assert stack.main([str(robot_root), str(tmp_path / "run")]) == 1
    assert "robocar_urdf cannot run in Gazebo" in capsys.readouterr().err
    assert not any(tmp_path.iterdir())


def test_the_core_cache_is_neither_read_nor_written(tmp_path):
    generated = tmp_path / "cache" / "robots" / ROBOTS[0].name / "generated"
    generated.mkdir(parents=True)
    (generated / "source.yaml").write_text("not: used\n", encoding="utf-8")
    assert stack.main([str(ROBOTS[0]), str(tmp_path / "run")]) == 0
    assert [path.name for path in generated.iterdir()] == ["source.yaml"]
    assert (generated / "source.yaml").read_text(encoding="utf-8") == "not: used\n"


def test_two_robots_keep_their_own_files(tmp_path):
    first, second = ROBOTS[:2]
    bridge = (
        tmp_path / "cache" / "robots" / first.name / "gazebo" / "gazebo_bridge.yaml"
    )
    assert stack.main([str(first), str(tmp_path / "first")]) == 0
    before = bridge.stat().st_mtime_ns
    assert stack.main([str(second), str(tmp_path / "second")]) == 0
    assert stack.main([str(first), str(tmp_path / "again")]) == 0
    assert bridge.stat().st_mtime_ns == before
    copies = [tmp_path / name / "controllers.yaml" for name in ("first", "again")]
    assert copies[0].read_bytes() == copies[1].read_bytes()


def _write_active(config_dir, robot_root, edit):
    definition = robot_root / "config" / "robot_definition.yaml"
    text = seeded_text(robot_root.name, definition.read_text(encoding="utf-8"))
    data = yaml.safe_load(text)
    edit(data)
    config_dir.mkdir()
    (config_dir / "active.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")


def test_two_config_folders_stay_separate(tmp_path, monkeypatch):
    for rate in (100, 50):
        config_dir = tmp_path / f"config{rate}"
        _write_active(
            config_dir,
            SO_ARM101,
            lambda data: data["controller_manager"].update(update_rate=rate),
        )
        monkeypatch.setenv("LUCY_CONFIG_DIR", str(config_dir))
        assert stack.main([str(SO_ARM101), str(tmp_path / f"run{rate}")]) == 0
    for rate in (100, 50):
        controllers = tmp_path / f"run{rate}" / "controllers.yaml"
        assert f"update_rate: {rate}" in controllers.read_text(encoding="utf-8")


def test_only_bridged_cameras_get_a_compressor(tmp_path, monkeypatch):
    def add_cameras(data):
        data["cameras"] = [
            {
                "name": name,
                "topic": f"/{name}/image",
                "compressed_topic": f"/{name}/jpeg",
                "message_type": "sensor_msgs/msg/CompressedImage",
                "external": False,
                "link": link,
            }
            for name, link in (("head", "base"), ("blank", " "))
        ]

    _write_active(tmp_path / "config", SO_ARM101, add_cameras)
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "config"))
    run_dir = tmp_path / "run"
    assert stack.main([str(SO_ARM101), str(run_dir)]) == 0
    bridge = yaml.safe_load((run_dir / "gazebo_bridge.yaml").read_text("utf-8"))
    bridged = [e["ros_topic_name"] for e in bridge if e["gz_type_name"] == "gz.msgs.Image"]
    assert bridged == ["/head/image"]
    cameras = yaml.safe_load((run_dir / "cameras.yaml").read_text("utf-8"))
    assert cameras == [["/head/image", "/head/jpeg"]]


def test_calibrated_limits_reach_the_simulated_urdf(tmp_path, monkeypatch):
    def calibrate(data):
        data["calibration"] = {"homing_offsets": {}}
        for actuator in data["actuators"]:
            actuator.update(offset=0.0, limit_min=-0.1, limit_max=0.1, default=0.0)

    _write_active(tmp_path / "config", SO_ARM101, calibrate)
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "config"))
    assert stack.main([str(SO_ARM101), str(tmp_path / "run")]) == 0
    urdf = ET.parse(tmp_path / "run" / "robot.urdf").getroot()
    limits = {
        joint.get("name"): (float(limit.get("lower")), float(limit.get("upper")))
        for joint in urdf.findall("joint")
        for limit in joint.findall("limit")
    }
    assert set(limits.values()) == {(-0.1, 0.1)}
    assert len(limits) == 6


def test_a_given_configuration_replaces_the_active_one(tmp_path, monkeypatch):
    def rate(value):
        return lambda data: data["controller_manager"].update(update_rate=value)

    for name, value in (("config", 100), ("given", 37)):
        _write_active(tmp_path / name, SO_ARM101, rate(value))
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path / "config"))
    given = tmp_path / "given" / "active.yaml"
    run_dir = tmp_path / "run"
    assert stack.main([str(SO_ARM101), str(run_dir), "--config", str(given)]) == 0
    assert "update_rate: 37" in (run_dir / "controllers.yaml").read_text("utf-8")
    assert (run_dir / "source.yaml").read_bytes() == given.read_bytes()


def test_a_failure_keeps_the_previous_run_folder(tmp_path, monkeypatch, capsys):
    def broken(*_args):
        raise ValueError("broken template")

    argv = [str(SO_ARM101), str(tmp_path / "run")]
    assert stack.main(argv) == 0
    before = {path.name: path.read_bytes() for path in (tmp_path / "run").iterdir()}
    _write_active(
        tmp_path / "config",
        SO_ARM101,
        lambda data: data["controller_manager"].update(update_rate=37),
    )
    given = ["--config", str(tmp_path / "config" / "active.yaml")]
    monkeypatch.setattr(generated, "render_gazebo_xacro", broken)
    assert stack.main([*argv, *given]) == 1
    assert "broken template" in capsys.readouterr().err
    after = {path.name: path.read_bytes() for path in (tmp_path / "run").iterdir()}
    assert after == before

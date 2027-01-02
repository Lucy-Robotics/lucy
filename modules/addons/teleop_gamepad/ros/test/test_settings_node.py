# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json
from pathlib import Path
import tomllib

from car import CAR
from lucy_teleop_gamepad import gamepad_node
from lucy_teleop_gamepad.gamepad_node import DriveTeleop
from lucy_teleop_gamepad.robot_controls import RobotControls
from lucy_teleop_gamepad.settings_node import GamepadSettings
import pytest
import rclpy
from rclpy.parameter import Parameter

ARM = RobotControls(
    actions=[
        {"action": "deadman", "input": "button", "required": True},
        {"action": "elbow", "input": "axis", "joint": "Elbow"},
    ],
    speed_scale=0.75,
    defaults={"xbox": {"deadman": 9, "elbow": None}},
)
SAVED_BEFORE = {**CAR.defaults["xbox"], "deadman": 10}


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    (tmp_path / "lucy").mkdir()
    settings = {"controller": "playstation", "controls": SAVED_BEFORE}
    (tmp_path / "lucy" / "gamepad.json").write_text(json.dumps(settings))
    rclpy.init()
    yield tmp_path / "lucy" / "gamepad"
    rclpy.try_shutdown()


def test_the_car_keeps_the_bindings_saved_before_robots_had_their_own(state):
    node = DriveTeleop("car", CAR)
    node.start()
    status = node._status_fields()
    assert status["controller"] == "playstation"
    assert status["controls"] == SAVED_BEFORE
    assert status["max_speed"] == 4.0
    assert status["actions"] == CAR.actions


def test_only_the_first_car_takes_them(state):
    DriveTeleop("car", CAR)
    assert DriveTeleop("car", CAR)._status_fields()["controls"] == SAVED_BEFORE
    second = DriveTeleop("second_car", CAR)
    assert second._status_fields()["controls"] == CAR.defaults["xbox"]


def test_an_outdated_file_of_the_robot_gives_its_defaults(state):
    state.mkdir()
    outdated = {"controller": "xbox", "controls": {"deadman": 10, "gone": 1}}
    (state / "car.json").write_text(json.dumps(outdated))
    status = DriveTeleop("car", CAR)._status_fields()
    assert status["controls"] == CAR.defaults["xbox"]


def test_the_unit_reads_a_robot_that_has_no_ros_package(state, tmp_path, monkeypatch):
    rclpy.try_shutdown()
    config = tmp_path / "modules" / "robots" / "my_arm" / "config"
    config.mkdir(parents=True)
    actions = [
        {"label": "", "hint": "", "degrees_per_s": 60, **action}
        for action in ARM.actions
    ]
    described = {"actions": actions, "defaults": ARM.defaults["xbox"]}
    (config / "gamepad.yaml").write_text(json.dumps(described))
    manifest = tomllib.loads((Path(__file__).parents[2] / "module.toml").read_text())
    for name, value in manifest["units"]["gamepad@"]["env"].items():
        value = value.replace("%w", str(tmp_path)).replace("%1", "my_arm")
        monkeypatch.setenv(name, value)
    started = []
    monkeypatch.setattr(
        rclpy, "spin", lambda node: started.append(node._status_fields())
    )
    gamepad_node.main()
    assert started[0]["controls"] == {"deadman": 9, "elbow": None}


def test_another_robot_ignores_them_and_saves_its_own(state):
    node = GamepadSettings("arm", ARM)
    node.start()
    assert node._status_fields()["controls"] == {"deadman": 9, "elbow": None}
    rebound = json.dumps({"deadman": 10, "elbow": {"axis": 3}})
    assert node.set_parameters([Parameter("controls", value=rebound)])[0].successful
    assert json.loads((state / "arm.json").read_text())["controls"]["deadman"] == 10
    assert GamepadSettings("arm", ARM)._status_fields()["controls"]["deadman"] == 10


def test_the_car_refuses_a_limit_at_runtime_and_a_wrong_mapping(state):
    node = DriveTeleop("car", CAR)
    node.start()
    for name, value in (("max_speed", 9.0), ("speed_scale", 2.0), ("controls", "{}")):
        assert not node.set_parameters([Parameter(name, value=value)])[0].successful
    assert node.set_parameters([Parameter("speed_scale", value=0.5)])[0].successful
    assert node._status_fields()["speed_scale"] == 0.5


def test_a_speed_out_of_range_at_startup_is_refused(state):
    rclpy.shutdown()
    rclpy.init(args=["--ros-args", "-p", "speed_scale:=2.0"])
    with pytest.raises(ValueError, match="speed_scale must be between 0 and 1"):
        GamepadSettings("arm", ARM)


def test_the_speed_of_an_arm_starts_as_described_and_can_be_set(state):
    node = GamepadSettings("arm", ARM)
    node.start()
    assert node._status_fields()["speed_scale"] == 0.75
    assert not node.set_parameters([Parameter("speed_scale", value=1.5)])[0].successful
    assert node.set_parameters([Parameter("speed_scale", value=0.5)])[0].successful
    assert node._status_fields()["speed_scale"] == 0.5

# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.ros2_control import CommandInterface
from lucy_config_generator.v1_hardware import board_controllers
from lucy_config_generator.v1_hardware import control_system
from lucy_config_generator.v1_hardware import JointLayout
import pytest
import yaml

MAPPING = Path(__file__).resolve().parent / "fixtures" / "test_mapping.yaml"
BOARD = "rp2040_left_arm"
PIN_ORDER = ["left_a_joint", "left_disabled_joint"]
LAYOUT = JointLayout(
    params=("virtual_pin",),
    command_interfaces=("position",),
    state_interfaces=("position",),
    position_limits=True,
)


@pytest.fixture
def out_of_order():
    data = yaml.safe_load(MAPPING.read_text(encoding="utf-8"))
    data["actuators"].reverse()
    return data


def test_joints_follow_the_virtual_pins_whatever_the_yaml_order(out_of_order):
    system = control_system(out_of_order, BOARD, {}, LAYOUT)
    assert [joint.name for joint in system.joints] == PIN_ORDER
    for controller in board_controllers(out_of_order, BOARD):
        assert list(dict(controller.parameters)["joints"]) == PIN_ORDER


def test_a_joint_without_a_urdf_limit_gets_no_command_range(out_of_order):
    limits = {"left_disabled_joint": (-0.5, 1.5)}
    unlimited, limited = control_system(out_of_order, BOARD, limits, LAYOUT).joints
    assert unlimited.command_interfaces == (CommandInterface("position"),)
    assert limited.command_interfaces == (CommandInterface("position", -0.5, 1.5),)

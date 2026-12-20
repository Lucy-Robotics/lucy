# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.shared_table import segment_name
from lucy_mujoco.shared_table import SharedTable
from lucy_mujoco.shared_table import table_layout
from one_joint_robot import NODE
import pytest


def test_the_layout_is_the_one_of_the_firmwares():
    offsets = {name: field[1] for name, field in table_layout(6).fields.items()}
    assert offsets["heartbeat"] == 128
    assert offsets["max_actuators"] == 136
    assert offsets["link_state"] == 140
    assert offsets["commands"] == 144
    assert offsets["torque_enabled"] == 144 + 3 * 6 * 4
    assert offsets["voltages"] == 144 + 9 * 6 * 4


@pytest.mark.parametrize(
    "domain, name",
    [
        ("3", "arm.domain3"),
        ("07", "arm.domain7"),
        ("", "arm.domain0"),
        ("x", "arm.domain0"),
    ],
)
def test_the_segment_name_carries_the_ros_domain(monkeypatch, domain, name):
    monkeypatch.setenv("ROS_DOMAIN_ID", domain)
    assert segment_name("/arm") == name


def test_a_missing_segment_is_not_attached(monkeypatch):
    monkeypatch.setenv("ROS_DOMAIN_ID", "0")
    assert SharedTable.attach("lucy_mujoco_missing", 1) is None


def test_a_segment_is_attached_once_its_header_is_filled(hardware_interface):
    assert SharedTable.attach(NODE, 1) is None
    hardware_interface.initialise()
    table = SharedTable.attach(NODE, 1)
    assert table is not None
    table.close()


def test_a_half_written_command_is_skipped(hardware_interface):
    hardware_interface.initialise()
    table = SharedTable.attach(NODE, 1)
    hardware_interface.command(0.5, torque_on=True)
    goals, torque_on = table.read_command()
    assert goals == hardware_interface.table["commands"]
    assert torque_on.all()
    hardware_interface.table["command_seq"] += 1
    assert table.read_command() is None
    table.close()

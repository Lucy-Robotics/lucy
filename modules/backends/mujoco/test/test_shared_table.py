# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.shared_table import SharedTable
from lucy_mujoco.shared_table import table_layout
from lucy_mujoco.shared_table import windows_name
from one_joint_robot import NODE


def test_the_layout_is_the_one_of_the_firmwares():
    offsets = {name: field[1] for name, field in table_layout(6).fields.items()}
    assert offsets["heartbeat"] == 128
    assert offsets["max_actuators"] == 136
    assert offsets["link_state"] == 140
    assert offsets["commands"] == 144
    assert offsets["torque_enabled"] == 144 + 3 * 6 * 4
    assert offsets["voltages"] == 144 + 9 * 6 * 4


def test_the_windows_name_is_the_one_of_the_hardware_interface():
    # The same case as in test_shared_memory_channel.cpp.
    assert windows_name("arm", "/run/user/1000/lucy/so1/shm/") == "arm.dir873b8c511223511e"


def test_a_missing_segment_is_not_attached(monkeypatch, tmp_path):
    monkeypatch.setenv("LUCY_SHM_DIR", str(tmp_path))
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
    hardware_interface.command(0.5, torque_on=True, servo_speed=2.0)
    goals, torque_on, speeds = table.read_command()
    assert goals == hardware_interface.table["commands"]
    assert torque_on.all()
    assert speeds == [2.0]
    hardware_interface.table["command_seq"] += 1
    assert table.read_command() is None
    table.close()

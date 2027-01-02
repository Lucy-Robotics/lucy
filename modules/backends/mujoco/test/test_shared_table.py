# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import logging

from lucy_mujoco.controller_link import ControllerLink
from lucy_mujoco.shared_table import LayoutMismatch
from lucy_mujoco.shared_table import SharedTable
from lucy_mujoco.shared_table import table_layout
from lucy_mujoco.shared_table import windows_name
from lucy_mujoco.shm_layout import LAYOUT_VERSION
from one_joint_robot import NODE
import pytest


def test_the_layout_is_the_one_of_the_firmwares():
    offsets = {name: field[1] for name, field in table_layout(6).fields.items()}
    assert offsets["layout_version"] == 8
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
    with pytest.raises(LayoutMismatch, match="no layout version yet"):
        SharedTable.attach(NODE, 1)
    hardware_interface.initialise()
    table = SharedTable.attach(NODE, 1)
    assert table is not None
    table.close()


def test_a_segment_of_another_layout_is_refused_and_reported_once(
    hardware_interface, caplog
):
    hardware_interface.initialise()
    other = LAYOUT_VERSION ^ 1
    hardware_interface.table["layout_version"] = other
    link = ControllerLink(NODE, 1)
    with caplog.at_level(logging.WARNING):
        assert link.follow() is None
        assert link.follow() is None
    assert len(caplog.records) == 1
    assert f"{other:#010x}" in caplog.text
    assert f"{LAYOUT_VERSION:#010x}" in caplog.text
    assert hardware_interface.table["heartbeat"] == 0


def test_a_mismatch_that_comes_back_after_an_attach_is_reported_again(
    hardware_interface, caplog
):
    hardware_interface.initialise()
    link = ControllerLink(NODE, 1)
    for version in (LAYOUT_VERSION ^ 1, LAYOUT_VERSION, LAYOUT_VERSION ^ 1):
        hardware_interface.table["layout_version"] = version
        link.follow()
        link.close()
    assert len(caplog.records) == 2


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

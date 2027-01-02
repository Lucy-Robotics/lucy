# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop_gamepad.control_handover import should_disable


def test_the_first_active_client_message_keeps_the_gamepad():
    assert not should_disable(None, "cp_1")


def test_the_same_client_republished_keeps_the_gamepad():
    assert not should_disable("cp_1", "cp_1")


def test_another_client_taking_control_disables_the_gamepad():
    assert should_disable("cp_1", "cp_2")


def test_releasing_control_disables_the_gamepad():
    assert should_disable("cp_1", "")

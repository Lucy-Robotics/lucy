# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_navigation.drive_gate import DriveGate


def _enabled_gate() -> DriveGate:
    gate = DriveGate(timeout=0.5)
    gate.set_enabled(True)
    return gate


def test_the_bridge_starts_disabled_and_forwards_nothing():
    gate = DriveGate(timeout=0.5)
    assert not gate.enabled
    assert not gate.accept_command(0.0)


def test_enabling_forwards_commands_without_a_stop():
    gate = DriveGate(timeout=0.5)
    assert not gate.set_enabled(True)
    assert gate.accept_command(0.0)


def test_disabling_sends_one_stop():
    gate = _enabled_gate()
    assert gate.set_enabled(False)
    assert not gate.set_enabled(False)
    assert not gate.accept_command(0.0)


def test_another_client_taking_control_disables_with_a_stop():
    gate = _enabled_gate()
    assert not gate.on_active_client("cp_1")
    assert gate.on_active_client("cp_2")
    assert not gate.enabled


def test_a_handover_while_disabled_sends_nothing():
    gate = DriveGate(timeout=0.5)
    gate.on_active_client("cp_1")
    assert not gate.on_active_client("")


def test_silent_cmd_vel_sends_one_stop_after_the_timeout():
    gate = _enabled_gate()
    gate.accept_command(1.0)
    assert not gate.timed_out(1.5)
    assert gate.timed_out(1.6)
    assert not gate.timed_out(2.0)


def test_no_timeout_stop_before_any_command():
    assert not _enabled_gate().timed_out(10.0)

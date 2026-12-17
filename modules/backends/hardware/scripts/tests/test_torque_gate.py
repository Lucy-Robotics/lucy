"""Torque gate: when the torque_enable commands are written."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from torque_gate import TorqueGate  # noqa: E402
from torque_gate import torque_values  # noqa: E402


def make_gate():
    sent = []
    gate = TorqueGate([("arm_torque", 3), ("jaw_torque", 1)], lambda n, v: sent.append((n, v)))
    return gate, sent


def make_armed_gate():
    """A gate that saw the lock free, as the registry publishes it when it starts."""
    gate, sent = make_gate()
    gate.on_active_client("")
    sent.clear()
    return gate, sent


def test_values_follow_the_flag_for_every_joint():
    assert torque_values(True, 3) == [1.0, 1.0, 1.0]
    assert torque_values(False, 2) == [0.0, 0.0]


def test_nothing_is_written_before_an_event():
    _gate, sent = make_gate()
    assert sent == []


def test_taking_control_turns_torque_on_for_each_controller():
    gate, sent = make_armed_gate()
    gate.on_active_client("cp_1")
    assert sent == [("arm_torque", [1.0] * 3), ("jaw_torque", [1.0])]


def test_releasing_control_turns_torque_off():
    gate, sent = make_armed_gate()
    gate.on_active_client("cp_1")
    sent.clear()
    gate.on_active_client("")
    assert sent == [("arm_torque", [0.0] * 3), ("jaw_torque", [0.0])]


def test_a_controller_that_starts_listening_gets_the_current_state():
    gate, sent = make_armed_gate()
    gate.on_active_client("cp_1")
    sent.clear()
    gate.on_subscribers({"arm_torque": 1})
    assert sent == [("arm_torque", [1.0] * 3)]


def test_a_respawned_controller_is_written_again_but_a_steady_one_is_not():
    gate, sent = make_gate()
    gate.on_subscribers({"arm_torque": 1})
    sent.clear()
    gate.on_subscribers({"arm_torque": 1})
    assert sent == []
    gate.on_subscribers({"arm_torque": 0})
    gate.on_subscribers({"arm_torque": 1})
    assert sent == [("arm_torque", [0.0] * 3)]


def test_torque_is_off_by_default_when_a_controller_appears():
    gate, sent = make_gate()
    gate.on_subscribers({"jaw_torque": 2})
    assert sent == [("jaw_torque", [0.0])]


def test_a_lock_held_when_the_gate_starts_keeps_torque_off():
    gate, sent = make_gate()
    gate.on_active_client("cp_1")
    assert sent == []
    gate.on_subscribers({"arm_torque": 1})
    assert sent == [("arm_torque", [0.0] * 3)]


def test_a_held_lock_at_startup_warns_once():
    warnings = []
    gate = TorqueGate([("arm_torque", 3)], lambda n, v: None, warnings.append)
    gate.on_active_client("cp_1")
    gate.on_active_client("cp_1")
    assert warnings == [
        "control held by cp_1 when the gate started: torque stays OFF "
        "until Control Robot is turned OFF then ON"
    ]
    gate.on_active_client("")
    gate.on_active_client("cp_1")
    assert len(warnings) == 1


def test_a_lock_taken_after_the_gate_saw_it_free_does_not_warn():
    warnings = []
    gate = TorqueGate([("arm_torque", 3)], lambda n, v: None, warnings.append)
    gate.on_active_client("")
    gate.on_active_client("cp_1")
    assert warnings == []


def test_the_republished_lock_writes_only_on_a_change():
    gate, sent = make_armed_gate()
    gate.on_active_client("")
    assert sent == []
    gate.on_active_client("cp_1")
    sent.clear()
    gate.on_active_client("cp_1")
    assert sent == []
    gate.on_active_client("")
    assert sent == [("arm_torque", [0.0] * 3), ("jaw_torque", [0.0])]
    sent.clear()
    gate.on_active_client("")
    assert sent == []


def test_a_fresh_off_then_on_after_a_held_lock_turns_torque_on():
    gate, sent = make_gate()
    gate.on_active_client("cp_1")
    gate.on_active_client("")
    sent.clear()
    gate.on_active_client("cp_1")
    assert sent == [("arm_torque", [1.0] * 3), ("jaw_torque", [1.0])]

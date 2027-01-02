"""Torque gate: when the torque_enable commands are written."""

from pathlib import Path
import socket
import sys
from types import ModuleType
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from torque_gate import LOCK_TIMEOUT_S  # noqa: E402
from torque_gate import run  # noqa: E402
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


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_clocked_gate():
    clock = FakeClock()
    sent, warnings = [], []
    gate = TorqueGate(
        [("arm_torque", 3)], lambda n, v: sent.append((n, v)), warnings.append, clock
    )
    gate.on_active_client("")
    gate.on_active_client("cp_1")
    sent.clear()
    return gate, sent, warnings, clock


def test_a_lock_republished_in_time_keeps_torque_on():
    gate, sent, _warnings, clock = make_clocked_gate()
    for _ in range(10):
        clock.now += 1.0
        gate.on_active_client("cp_1")
        gate.check_lock_fresh()
    assert gate.enabled and sent == []


def test_a_silent_registry_turns_torque_off_and_warns():
    gate, sent, warnings, clock = make_clocked_gate()
    clock.now += LOCK_TIMEOUT_S
    gate.check_lock_fresh()
    assert not gate.enabled
    assert sent == [("arm_torque", [0.0] * 3)]
    assert len(warnings) == 1


def test_a_lock_still_held_after_the_registry_returns_keeps_torque_off():
    gate, sent, _warnings, clock = make_clocked_gate()
    clock.now += LOCK_TIMEOUT_S
    gate.check_lock_fresh()
    sent.clear()
    gate.on_active_client("cp_1")
    assert not gate.enabled and sent == []


def test_a_fresh_off_then_on_after_a_silent_registry_turns_torque_on():
    gate, sent, _warnings, clock = make_clocked_gate()
    clock.now += LOCK_TIMEOUT_S
    gate.check_lock_fresh()
    gate.on_active_client("")
    sent.clear()
    gate.on_active_client("cp_1")
    assert gate.enabled
    assert sent == [("arm_torque", [1.0] * 3)]


def test_no_lock_ever_seen_writes_nothing_on_poll():
    clock = FakeClock()
    sent = []
    gate = TorqueGate([("arm_torque", 3)], lambda n, v: sent.append((n, v)), clock=clock)
    clock.now += 60.0
    gate.check_lock_fresh()
    assert sent == []


def listens(port):
    with socket.socket() as client:
        return client.connect_ex(("127.0.0.1", port)) == 0


def fake_ros(monkeypatch, spin):
    node = MagicMock()
    rclpy = MagicMock()
    rclpy.node.Node.return_value = node
    rclpy.spin = lambda _node: spin(node.create_subscription.call_args.args[2])
    names = ModuleType("controller_names")
    names.torque_enable_controllers = lambda _path: [("arm_torque", 3)]
    for name, module in {
        "rclpy": rclpy,
        "rclpy.node": rclpy.node,
        "rclpy.qos": rclpy.qos,
        "std_msgs": MagicMock(),
        "std_msgs.msg": MagicMock(),
        "lucy_config_generator": ModuleType("lucy_config_generator"),
        "lucy_config_generator.controller_names": names,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)


@pytest.mark.parametrize("holder", ["", "cp_1"])
def test_the_gate_is_ready_once_it_heard_the_lock_free_or_held(monkeypatch, holder):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    seen = []

    def spin(on_lock):
        seen.append(listens(port))
        on_lock(SimpleNamespace(data=holder))
        on_lock(SimpleNamespace(data=holder))
        seen.append(listens(port))

    fake_ros(monkeypatch, spin)
    assert run(Path("controllers.yaml"), port) == 0
    assert seen == [False, True]
    assert not listens(port)

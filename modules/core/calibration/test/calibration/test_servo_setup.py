"""Interactive setup of angular servos without encoders on microcontroller boards."""

from __future__ import annotations

import math

from lucy_calibration.servo_setup import JogLimits
from lucy_calibration.servo_setup import plan_jog
from lucy_calibration.servo_setup import SetupError
from lucy_calibration.servo_setup import SetupSession
from lucy_calibration.servo_setup import SimServoBackend
import pytest

LIMITS = JogLimits(min_deg=10.0, max_deg=170.0, rest_deg=90.0, max_step_deg=2.0)
INTERNAL = {"id": "internal", "kind": "internal_pwm", "channels": 18}
PCA = {"id": "pca0", "kind": "i2c_pca9685", "address": 0x40}


def test_an_unknown_position_starts_at_rest_never_at_the_target():
    steps = plan_jog(None, 170.0, LIMITS)
    assert steps[0] == 90.0
    assert steps[-1] == 170.0


def test_every_step_is_small_and_inside_the_limits():
    steps = plan_jog(30.0, 160.0, LIMITS)
    pairs = list(zip([30.0, *steps], steps))
    assert all(abs(b - a) <= LIMITS.max_step_deg + 1e-9 for a, b in pairs)
    assert all(LIMITS.min_deg <= s <= LIMITS.max_deg for s in steps)


@pytest.mark.parametrize("target,end", [(-50.0, 10.0), (400.0, 170.0)])
def test_targets_beyond_the_limits_are_clamped(target, end):
    assert plan_jog(90.0, target, LIMITS)[-1] == end


def test_rest_outside_the_limits_is_refused():
    with pytest.raises(ValueError):
        JogLimits(min_deg=10.0, max_deg=20.0, rest_deg=90.0)


def _session(addresses=None):
    backend = SimServoBackend({"rp2040_torso_head": addresses or [0x40]})
    session = SetupSession(backend, "inmoov_i2", sleep=lambda _s: None)
    session.add_board("rp2040_torso_head", "ABC123")
    session.add_bus("rp2040_torso_head", dict(INTERNAL))
    session.add_bus("rp2040_torso_head", dict(PCA))
    return session, backend


def test_a_move_needs_the_servo_to_be_armed_first():
    session, backend = _session()
    session.map_joint("head_jaw", "rp2040_torso_head", "pca0", 7)
    with pytest.raises(SetupError, match="not armed"):
        session.jog("head_jaw", 90.0)
    assert backend.history == []


def test_the_first_move_goes_to_rest_then_ramps_to_the_target():
    session, backend = _session()
    session.map_joint("head_jaw", "rp2040_torso_head", "pca0", 7)
    session.arm("head_jaw")
    session.jog("head_jaw", 100.0, max_step_deg=5.0)
    angles = [h[3] for h in backend.history]
    assert angles[0] == 90.0 and angles[-1] == 100.0
    assert all(abs(b - a) <= 5.0 for a, b in zip(angles, angles[1:]))


def test_a_fresh_servo_cannot_leave_a_small_window_around_rest():
    session, backend = _session()
    session.map_joint("a", "rp2040_torso_head", "internal", 1)
    session.arm("a")
    assert session.jog("a", 0.0) == 60.0
    assert session.jog("a", 180.0) == 120.0
    assert max(h[3] for h in backend.history) <= 120.0


def test_widening_the_window_is_an_explicit_step_by_step_call():
    session, _ = _session()
    session.map_joint("a", "rp2040_torso_head", "internal", 1)
    session.arm("a")
    assert session.widen("a") == 40.0
    assert session.jog("a", 180.0) == 130.0
    with pytest.raises(SetupError, match="positive"):
        session.widen("a", 0.0)


def test_the_window_never_exceeds_the_servo_travel():
    session, _ = _session()
    session.map_joint("a", "rp2040_torso_head", "internal", 1)
    session.arm("a")
    for _ in range(20):
        session.widen("a")
    assert session.jog("a", 400.0) == 180.0
    assert session.jog("a", -50.0) == 0.0


def test_every_step_waits_before_the_next_one():
    waits: list[float] = []
    backend = SimServoBackend()
    session = SetupSession(backend, "r", step_delay_s=0.05, sleep=waits.append)
    session.add_board("rp2040_torso_head")
    session.add_bus("rp2040_torso_head", dict(INTERNAL))
    session.map_joint("a", "rp2040_torso_head", "internal", 1)
    session.arm("a")
    session.jog("a", 100.0)
    assert len(waits) == len(backend.history) and set(waits) == {0.05}


def test_arming_another_servo_releases_the_first():
    session, backend = _session()
    session.map_joint("a", "rp2040_torso_head", "internal", 1)
    session.map_joint("b", "rp2040_torso_head", "internal", 2)
    session.arm("a")
    session.jog("a", 90.0)
    session.arm("b")
    assert ("rp2040_torso_head", "internal", 1) not in backend.angles
    with pytest.raises(SetupError, match="not armed"):
        session.jog("a", 95.0)


def test_disarm_stops_driving_the_channel():
    session, backend = _session()
    session.map_joint("a", "rp2040_torso_head", "pca0", 3)
    session.arm("a")
    session.jog("a", 90.0)
    session.disarm()
    assert backend.angles == {}


def test_two_joints_cannot_share_a_channel():
    session, _ = _session()
    session.map_joint("a", "rp2040_torso_head", "pca0", 3)
    with pytest.raises(SetupError, match="already uses"):
        session.map_joint("b", "rp2040_torso_head", "pca0", 3)


def test_mapping_checks_bus_channel_servo_type_and_direction():
    session, _ = _session()
    with pytest.raises(SetupError, match="no bus"):
        session.map_joint("a", "rp2040_torso_head", "nope", 1)
    with pytest.raises(SetupError, match="channel must be"):
        session.map_joint("a", "rp2040_torso_head", "pca0", 17)
    with pytest.raises(SetupError, match="servo_type"):
        session.map_joint("a", "rp2040_torso_head", "pca0", 1, servo_type="90")
    with pytest.raises(SetupError, match="direction"):
        session.map_joint("a", "rp2040_torso_head", "pca0", 1, direction=2)


def test_a_mark_needs_a_move_first():
    session, _ = _session()
    session.map_joint("a", "rp2040_torso_head", "pca0", 3)
    with pytest.raises(SetupError, match="has not been moved"):
        session.mark("a", "min")


def test_two_pca_on_the_same_address_are_refused():
    session, _ = _session()
    with pytest.raises(SetupError, match="share an I2C address"):
        session.add_bus("rp2040_torso_head", {"id": "pca1", "kind": "i2c_pca9685"})


def test_the_i2c_scan_comes_from_the_board():
    session, _ = _session([0x40, 0x41])
    assert session.scan_i2c("rp2040_torso_head") == [0x40, 0x41]
    with pytest.raises(SetupError, match="unknown board"):
        session.scan_i2c("rp2040_missing")


def test_three_boards_with_one_pca_produce_a_valid_disabled_config():
    backend = SimServoBackend()
    session = SetupSession(backend, "inmoov_i2", sleep=lambda _s: None)
    for board in ("rp2040_left_arm", "rp2040_right_arm", "rp2040_torso_head"):
        session.add_board(board)
        session.add_bus(board, dict(INTERNAL))
    session.add_bus("rp2040_torso_head", dict(PCA))
    session.map_joint("left_elbow_x_joint", "rp2040_left_arm", "internal", 3)
    session.map_joint("head_jaw", "rp2040_torso_head", "pca0", 7, servo_type="300")
    session.arm("head_jaw")
    session.jog("head_jaw", 150.0)
    session.mark("head_jaw", "max")
    session.jog("head_jaw", 150.0)
    config = session.to_config()
    jaw = next(a for a in config["actuators"] if a["id"] == "head_jaw")
    assert jaw["enabled"] is False
    assert jaw["physical_pin"] == 25
    assert math.isclose(jaw["limit_max"], math.radians(150.0))
    assert (
        config["boards"]["rp2040_torso_head"]["board_class"] == "internal_servo_i2c_pwm"
    )
    assert config["boards"]["rp2040_left_arm"]["board_class"] == "internal_servo_only"
    assert [a["virtual_pin"] for a in config["actuators"]] == [0, 0]

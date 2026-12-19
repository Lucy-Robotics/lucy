# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Rust tables generated for boards that declare buses."""

from __future__ import annotations

import copy
from pathlib import Path

from lucy_config_generator.generate import generate_from_xacro_string_for_tests

import pytest
import yaml

FIXTURES = Path(__file__).parent / "fixtures"
BOARD = "rp2040_torso_head"


def _mapping():
    data = yaml.safe_load((FIXTURES / "test_mapping.yaml").read_text(encoding="utf-8"))
    data = copy.deepcopy(data)
    board = data["boards"][BOARD]
    board["buses"] = [
        {"id": "internal", "kind": "internal_pwm", "channels": 18},
        {"id": "pca0", "kind": "i2c_pca9685", "address": 0x41, "frequency_hz": 60},
    ]
    board.pop("internal_servo_slots", None)
    for a in data["actuators"]:
        if a["board"] == BOARD:
            a["enabled"] = False
    return data


def _render(data):
    urdf = (FIXTURES / "test_robot.urdf.xacro").read_text(encoding="utf-8")
    return generate_from_xacro_string_for_tests(data, urdf, {"firmware"}, None)[
        f"config_{BOARD}.rs"
    ]


def _actuators(data):
    return [a for a in data["actuators"] if a["board"] == BOARD]


def test_disabled_actuators_are_listed_but_never_driven():
    rs = _render(_mapping())
    assert "pub const PWM_SERVOS: [PwmServo; 0]" in rs
    assert "pub const PCA_SERVOS: [PcaServo; 0]" in rs
    count = len(_actuators(_mapping()))
    assert f"pub const JOINTS: usize = {count};" in rs


def test_enabled_actuator_on_a_pca_lands_in_the_pca_table():
    data = _mapping()
    actuator = _actuators(data)[0]
    actuator.update(enabled=True, physical_pin=18 + 5, servo_type="180")
    rs = _render(data)
    assert "PcaBus { address: 0x41, frequency_hz: 60 }" in rs
    assert f"PcaServo {{ slot: {actuator['virtual_pin']}, bus: 0, channel: 4," in rs
    assert "amplitude: 3.141592653589793" in rs
    assert "pub const PWM_SERVOS: [PwmServo; 0]" in rs


def test_enabled_actuator_on_the_internal_pads_lands_in_the_pwm_table():
    data = _mapping()
    actuator = _actuators(data)[0]
    actuator.update(enabled=True, physical_pin=3, servo_type="270")
    rs = _render(data)
    assert f"PwmServo {{ slot: {actuator['virtual_pin']}, channel: 2," in rs
    assert "min_pulse: 500, max_pulse: 2500 }" in rs
    assert "pub const PCA_SERVOS: [PcaServo; 0]" in rs


def test_pulse_range_can_be_set_per_servo():
    data = _mapping()
    actuator = _actuators(data)[0]
    actuator.update(
        enabled=True, physical_pin=1, pulse_min_us=600, pulse_max_us=2400
    )
    assert "min_pulse: 600, max_pulse: 2400 }" in _render(data)


def test_the_i2c_pins_default_to_the_servo2040_header_and_can_be_overridden():
    assert "I2C_SDA: u8 = 20;" in _render(_mapping())
    data = _mapping()
    data["boards"][BOARD]["buses"][1].update(sda=4, scl=5)
    rs = _render(data)
    assert "I2C_SDA: u8 = 4;" in rs and "I2C_SCL: u8 = 5;" in rs


def test_a_board_without_buses_keeps_its_old_output():
    data = yaml.safe_load((FIXTURES / "test_mapping.yaml").read_text(encoding="utf-8"))
    urdf = (FIXTURES / "test_robot.urdf.xacro").read_text(encoding="utf-8")
    out = generate_from_xacro_string_for_tests(data, urdf, {"firmware"}, None)
    assert "config_rp2040_left_arm.c" in out
    assert "config_rp2040_left_arm.rs" not in out


@pytest.mark.parametrize("low,high", [(0, 2500), (2500, 500), (500, 30000)])
def test_a_bad_pulse_range_is_rejected(low, high):
    data = _mapping()
    actuator = _actuators(data)[0]
    actuator.update(enabled=True, physical_pin=1, pulse_min_us=low, pulse_max_us=high)
    with pytest.raises(ValueError, match="pulse_min_us"):
        _render(data)


def test_an_actuator_pin_outside_every_bus_is_rejected():
    data = _mapping()
    actuator = _actuators(data)[0]
    actuator.update(enabled=True, physical_pin=99)
    with pytest.raises(ValueError):
        _render(data)

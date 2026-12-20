# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Schema v2: board buses and bus/channel actuator mapping."""

from __future__ import annotations

import copy

from lucy_config_generator.buses import expand_buses
from lucy_config_generator.schema import validate_hardware_yaml

import pytest


def _board(buses):
    return {
        "serial_id": "",
        "board_class": "internal_servo_i2c_pwm",
        "firmware_target": "t",
        "compile_definition": "USE_TORSO",
        "topic_actuators": "actuators/torso",
        "topic_sensors": "sensors/torso",
        "controller": {
            "name": "c",
            "type": "joint_trajectory_controller/JointTrajectoryController",
        },
        "buses": buses,
    }


def _actuator(aid, vpin, **kw):
    a = {
        "id": aid,
        "urdf_joint": f"{aid}_joint",
        "board": "rp2040_torso_head",
        "virtual_pin": vpin,
        "servo_type": "180",
        "offset": 0.0,
        "direction": 1,
        "scale": 1,
        "limit_min": 0.0,
        "limit_max": 3.14159,
        "default": 1.5708,
        "enabled": False,
    }
    a.update(kw)
    return a


BUSES = [
    {"id": "internal", "kind": "internal_pwm", "channels": 18},
    {"id": "pca0", "kind": "i2c_pca9685", "address": 0x40, "frequency_hz": 50},
]


def _data(actuators, buses=None):
    return {
        "version": 1,
        "robot_name": "t",
        "firmware": {"source_dir": "x", "build_dir": "y"},
        "controller_manager": {"update_rate": 100},
        "boards": {"rp2040_torso_head": _board(copy.deepcopy(buses or BUSES))},
        "actuators": actuators,
        "sensors": [],
    }


def test_pins_and_slots_are_derived_from_buses():
    data = _data(
        [
            _actuator("a", 0, bus="internal", channel=3),
            _actuator("b", 1, bus="pca0", channel=5),
        ]
    )
    out, errors = expand_buses(data)
    assert errors == []
    assert out["boards"]["rp2040_torso_head"]["internal_servo_slots"] == 34
    assert [a["physical_pin"] for a in out["actuators"]] == [3, 23]
    validate_hardware_yaml(data)
    assert "physical_pin" not in data["actuators"][0]  # input not mutated


def test_v1_file_without_buses_is_unchanged():
    data = _data([_actuator("a", 0, physical_pin=2)])
    del data["boards"]["rp2040_torso_head"]["buses"]
    data["boards"]["rp2040_torso_head"]["internal_servo_slots"] = 18
    out, errors = expand_buses(data)
    assert errors == [] and out == data
    validate_hardware_yaml(data)


@pytest.mark.parametrize(
    "buses,needle",
    [
        ([{"id": "x", "kind": "spi"}], "kind must be one of"),
        ([{"id": "p", "kind": "i2c_pca9685", "address": 0x10}], "address must be"),
        ([{"id": "p", "kind": "i2c_pca9685", "frequency_hz": 5}], "frequency_hz"),
        (
            [{"id": "p", "kind": "i2c_pca9685"}, {"id": "q", "kind": "i2c_pca9685"}],
            "share an I2C address",
        ),
        ([{"id": "i", "kind": "internal_pwm", "channels": 19}], "channels must be"),
        (
            [{"id": "i", "kind": "internal_pwm"}, {"id": "i", "kind": "internal_pwm"}],
            "duplicate bus id",
        ),
        ([], "non-empty list"),
    ],
)
def test_invalid_buses_are_rejected(buses, needle):
    data = _data([_actuator("a", 0, bus="internal", channel=1)])
    data["boards"]["rp2040_torso_head"]["buses"] = buses
    with pytest.raises(ValueError, match=needle):
        validate_hardware_yaml(data)


def test_two_pca_buses_with_distinct_addresses_are_allowed():
    buses = [
        {"id": "pca0", "kind": "i2c_pca9685", "address": 0x40},
        {"id": "pca1", "kind": "i2c_pca9685", "address": 0x41},
    ]
    data = _data([_actuator("a", 0, bus="pca1", channel=1)], buses)
    out, errors = expand_buses(data)
    assert errors == [] and out["actuators"][0]["physical_pin"] == 17


@pytest.mark.parametrize(
    "extra,needle",
    [
        ({"bus": "nope", "channel": 1}, "unknown bus"),
        ({"bus": "pca0", "channel": 17}, "channel must be"),
        ({"bus": "pca0", "channel": 0}, "channel must be"),
        ({"bus": "pca0", "channel": 2, "physical_pin": 5}, "does not match"),
    ],
)
def test_bad_actuator_mapping_is_rejected(extra, needle):
    with pytest.raises(ValueError, match=needle):
        validate_hardware_yaml(_data([_actuator("a", 0, **extra)]))


def test_enabled_actuators_cannot_share_a_channel():
    data = _data(
        [
            _actuator("a", 0, bus="pca0", channel=1, enabled=True),
            _actuator("b", 1, bus="pca0", channel=1, enabled=True),
        ]
    )
    with pytest.raises(ValueError, match="already driven by a"):
        validate_hardware_yaml(data)


def test_slots_must_match_buses_when_given():
    data = _data([_actuator("a", 0, bus="internal", channel=1)])
    data["boards"]["rp2040_torso_head"]["internal_servo_slots"] = 16
    with pytest.raises(ValueError, match="does not match the 34 channels"):
        validate_hardware_yaml(data)


def _without_sensors(text):
    import re

    text = re.sub(r"\n?[ \t]*<sensor name=.*?</sensor>", "", text, flags=re.S)
    return re.sub(r"\n[ \t]*- \w+_sensors(?=\n)", "", text)


def test_bus_form_generates_the_same_ros2_control_as_physical_pins():
    from pathlib import Path

    import yaml

    from lucy_config_generator.generate import generate_from_xacro_string_for_tests

    fixtures = Path(__file__).parent / "fixtures"
    urdf = (fixtures / "test_robot.urdf.xacro").read_text(encoding="utf-8")
    pins = yaml.safe_load((fixtures / "test_mapping.yaml").read_text(encoding="utf-8"))
    buses = copy.deepcopy(pins)
    internal = {
        bid
        for bid, b in buses["boards"].items()
        if b["board_class"] == "internal_servo_only"
    }
    assert internal
    for bid in internal:
        slots = buses["boards"][bid]["internal_servo_slots"]
        buses["boards"][bid]["buses"] = [
            {"id": "internal", "kind": "internal_pwm", "channels": slots}
        ]
    for a in buses["actuators"]:
        if a["board"] in internal:
            a["bus"] = "internal"
            a["channel"] = a.pop("physical_pin")
    targets = {"ros2_control", "controllers"}
    expected = generate_from_xacro_string_for_tests(pins, urdf, targets, None)
    got = generate_from_xacro_string_for_tests(buses, urdf, targets, None)
    assert {name: _without_sensors(text) for name, text in got.items()} == expected

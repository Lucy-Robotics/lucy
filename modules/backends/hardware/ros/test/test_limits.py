# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_hardware.limits import generated_limit_mismatches

_JAW_ACTUATOR = {
    "id": "jaw",
    "urdf_joint": "Jaw",
    "limit_min": 0.0,
    "limit_max": 2.0,
    "offset": 1.0,
    "default": 1.0,
    "direction": 1,
    "scale": 1,
}

_JAW_XACRO = (
    '<joint name="Jaw">'
    '<param name="offset">1</param>'
    '<param name="limit_min">0</param>'
    '<param name="limit_max">2</param>'
    '<param name="min">-1</param>'
    '<param name="max">1</param>'
    "</joint>"
)


def test_generated_limit_mismatches_finds_nothing_wrong_when_values_match():
    config = {"actuators": [_JAW_ACTUATOR]}
    assert generated_limit_mismatches(_JAW_XACRO, config) == []


def test_generated_limit_mismatches_flags_a_missing_joint():
    config = {"actuators": [_JAW_ACTUATOR]}
    problems = generated_limit_mismatches("<robot></robot>", config)
    assert problems == ["Jaw: not in the generated xacro"]


def test_generated_limit_mismatches_flags_a_missing_param():
    xacro = _JAW_XACRO.replace('<param name="min">-1</param>', "")
    problems = generated_limit_mismatches(xacro, {"actuators": [_JAW_ACTUATOR]})
    assert problems == ["Jaw: no min param"]


def test_generated_limit_mismatches_flags_a_wrong_value():
    xacro = _JAW_XACRO.replace(
        '<param name="offset">1</param>', '<param name="offset">5</param>'
    )
    problems = generated_limit_mismatches(xacro, {"actuators": [_JAW_ACTUATOR]})
    assert problems == ["Jaw: offset is 5, expected 1"]


def test_uncalibrated_actuators_have_no_limits_to_check():
    actuator = {k: v for k, v in _JAW_ACTUATOR.items() if k != "offset"}
    for key in ("limit_min", "limit_max", "default"):
        actuator.pop(key)
    assert (
        generated_limit_mismatches("<robot></robot>", {"actuators": [actuator]}) == []
    )


def test_generated_limit_mismatches_skips_actuators_with_no_urdf_joint():
    actuator = dict(_JAW_ACTUATOR, urdf_joint="")
    assert (
        generated_limit_mismatches("<robot></robot>", {"actuators": [actuator]}) == []
    )

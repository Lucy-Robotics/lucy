# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for lucy_calibration.rules.preset."""

from __future__ import annotations

from calibration_fixtures import CONFIG
from calibration_fixtures import REAL_ARM
from lucy_calibration.rules import homing_offsets_by_actuator
from lucy_calibration.rules import set_calibration_block
from lucy_config_generator.limits import urdf_limits_from_config
import yaml


def test_homing_offsets_are_keyed_by_actuator():
    offsets = homing_offsets_by_actuator(REAL_ARM, CONFIG)
    assert offsets["pitch"] == -1154
    assert offsets["jaw"] == 1389


def test_records_without_a_homing_offset_are_skipped():
    record = {"id": 1, "range_min": 1, "range_max": 2}
    assert homing_offsets_by_actuator({"m": record}, CONFIG) == {}


def test_calibration_block_is_added_and_replaced_without_touching_the_rest():
    text = "# keep me\nversion: 1\nactuators: []\n"
    once = set_calibration_block(
        text, calibrated_at="T1", homing_offsets={"a": 1}, adapter_serial="S1"
    )
    twice = set_calibration_block(
        once, calibrated_at="T2", homing_offsets={"a": -2}, adapter_serial="S2"
    )
    assert twice.startswith("# keep me\nversion: 1\nactuators: []\n")
    assert twice.count("calibration:") == 1
    data = yaml.safe_load(twice)
    assert data["calibration"] == {
        "adapter_serial": "S2",
        "calibrated_at": "T2",
        "homing_offsets": {"a": -2},
    }


def test_calibration_block_keeps_keys_after_it():
    text = "calibration:\n  adapter_serial: old\n  homing_offsets: {}\nsensors: []\n"
    out = set_calibration_block(text, calibrated_at="T", homing_offsets={})
    assert yaml.safe_load(out)["sensors"] == []
    assert yaml.safe_load(out)["calibration"]["adapter_serial"] == ""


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


def test_urdf_limits_from_config_maps_each_mapped_actuator():
    limits = urdf_limits_from_config({"actuators": [_JAW_ACTUATOR]})
    assert limits == {"Jaw": (-1.0, 1.0)}


def test_urdf_limits_from_config_skips_actuators_with_no_urdf_joint():
    actuator = dict(_JAW_ACTUATOR, urdf_joint="")
    assert urdf_limits_from_config({"actuators": [actuator]}) == {}


def test_uncalibrated_actuators_have_no_limits():
    actuator = {k: v for k, v in _JAW_ACTUATOR.items() if k != "offset"}
    for key in ("limit_min", "limit_max", "default"):
        actuator.pop(key)
    assert urdf_limits_from_config({"actuators": [actuator]}) == {}

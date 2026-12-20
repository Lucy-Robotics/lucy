# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.generate import _jinja_env
from lucy_config_generator.servo2040_board import render_firmware_servo2040

CI_CONFIG = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "modules" / "backends" / "hardware").is_dir()
) / ("modules/backends/hardware/firmwares/rp2040/ci/config_servo2040_ci.rs")

BOARD = "rp2040_ci"


def _actuator(name, slot, pin, servo_type, enabled):
    return {
        "id": name,
        "board": BOARD,
        "virtual_pin": slot,
        "physical_pin": pin,
        "servo_type": servo_type,
        "default": 1.5708,
        "limit_min": 0.0,
        "limit_max": 3.14159,
        "enabled": enabled,
    }


DATA = {
    "boards": {
        BOARD: {
            "buses": [
                {"id": "internal", "kind": "internal_pwm", "channels": 18},
                {"id": "pca0", "kind": "i2c_pca9685", "address": 0x40},
            ]
        }
    },
    "actuators": [
        _actuator("internal_270", 0, 5, "270", True),
        _actuator("internal_300", 1, 12, "300", True),
        _actuator("internal_off", 2, 3, "180", False),
        _actuator("expander_180", 3, 19, "180", True),
        _actuator("expander_270", 4, 21, "270", True),
    ],
}


def test_the_checked_in_firmware_sample_is_what_the_generator_renders():
    rendered = render_firmware_servo2040(DATA, BOARD, _jinja_env())
    assert CI_CONFIG.read_text(encoding="utf-8") == rendered

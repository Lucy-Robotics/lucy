# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import math
from typing import Any

import jinja2

from .buses import board_buses
from .buses import BUS_I2C_PCA9685
from .buses import locate_pin
from .buses import PCA9685_DEFAULT_ADDRESS
from .buses import SERVO_FREQUENCY_DEFAULT

SERVO2040_SDA = 20
SERVO2040_SCL = 21
PULSE_MIN_US = 500
PULSE_MAX_US = 2500
PULSE_FRAME_US = 20000
SERVO_TRAVEL_DEG = {"180": 180.0, "270": 270.0, "300": 300.0}


def has_buses(data: dict[str, Any], board_id: str) -> bool:
    return "buses" in data["boards"][board_id]


def _servo(actuator: dict[str, Any], channel: int) -> dict[str, Any]:
    travel = SERVO_TRAVEL_DEG[str(actuator["servo_type"]).strip('"')]
    low = int(actuator.get("pulse_min_us", PULSE_MIN_US))
    high = int(actuator.get("pulse_max_us", PULSE_MAX_US))
    if not 0 < low < high <= PULSE_FRAME_US:
        raise ValueError(
            f"actuator {actuator['id']}: pulse_min_us {low} and pulse_max_us {high} "
            f"must satisfy 0 < min < max <= {PULSE_FRAME_US}"
        )
    return {
        "id": actuator["id"],
        "slot": int(actuator["virtual_pin"]),
        "channel": channel - 1,
        "amplitude": repr(math.radians(travel)),
        "min_pulse": low,
        "max_pulse": high,
    }


def render_firmware_servo2040(
    data: dict[str, Any], board_id: str, env: jinja2.Environment
) -> str:
    board = data["boards"][board_id]
    errors: list[str] = []
    buses = board_buses(board_id, board, errors)
    if buses is None:
        raise ValueError("\n".join(errors))
    pca_buses = [b for b in buses if b["kind"] == BUS_I2C_PCA9685]
    pca_index = {b["id"]: i for i, b in enumerate(pca_buses)}
    actuators = sorted(
        (a for a in data["actuators"] if a["board"] == board_id),
        key=lambda a: int(a["virtual_pin"]),
    )
    pwm: list[dict[str, Any]] = []
    pca: list[dict[str, Any]] = []
    for actuator in actuators:
        if not actuator.get("enabled", False):
            continue
        bus, channel = locate_pin(buses, int(actuator["physical_pin"]))
        servo = _servo(actuator, channel)
        if bus["kind"] == BUS_I2C_PCA9685:
            pca.append({**servo, "bus": pca_index[bus["id"]]})
        else:
            pwm.append(servo)
    i2c = next(iter(pca_buses), {})
    return env.get_template("config_servo2040_board.rs.j2").render(
        board_id=board_id,
        sda=i2c.get("sda", SERVO2040_SDA),
        scl=i2c.get("scl", SERVO2040_SCL),
        joints=[
            {
                "id": a["id"],
                "default": repr(float(a["default"])),
                "limit_min": repr(float(a["limit_min"])),
                "limit_max": repr(float(a["limit_max"])),
            }
            for a in actuators
        ],
        pwm=pwm,
        pca_buses=[
            {
                "id": b["id"],
                "address": f"0x{int(b.get('address', PCA9685_DEFAULT_ADDRESS)):02X}",
                "frequency_hz": int(b.get("frequency_hz", SERVO_FREQUENCY_DEFAULT)),
            }
            for b in pca_buses
        ],
        pca=pca,
    )

# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Board buses: where a board's servo channels come from (schema v2, additive).

A board may list ``buses`` in order. Each bus owns ``channels`` consecutive
output channels, numbered from 1 inside the bus:

* ``internal_pwm``: the microcontroller's own servo pads (Servo2040: 18).
* ``i2c_pca9685``: a PCA9685 on the board's I2C pins (16 channels).

An actuator may then say ``bus`` and ``channel`` instead of ``physical_pin``.
``physical_pin`` stays the board-wide index (the buses laid end to end, in
order), so v1 files, the generator and the firmware keep working: it is derived
from ``bus`` + ``channel``, and ``internal_servo_slots`` from the bus sizes.
When both forms are given they must agree.
"""

from __future__ import annotations

import copy
from typing import Any

BUS_INTERNAL_PWM = "internal_pwm"
BUS_I2C_PCA9685 = "i2c_pca9685"
BUS_KINDS = frozenset({BUS_INTERNAL_PWM, BUS_I2C_PCA9685})

# Servo2040 exposes 18 servo pads; a PCA9685 has 16 outputs.
INTERNAL_PWM_MAX_CHANNELS = 18
PCA9685_CHANNELS = 16
PCA9685_ADDRESS_MIN = 0x40
PCA9685_ADDRESS_MAX = 0x7F
PCA9685_DEFAULT_ADDRESS = 0x40
# Hobby servos run at 50 Hz; the PCA9685 can do 24..1526 Hz.
PCA9685_FREQUENCY_MIN = 24
PCA9685_FREQUENCY_MAX = 1526
SERVO_FREQUENCY_DEFAULT = 50


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_bus(board_id: str, bus: Any, errors: list[str]) -> int | None:
    """Return the bus channel count, or None when the bus is invalid."""
    if not isinstance(bus, dict):
        errors.append(f"board {board_id}: each bus must be a mapping")
        return None
    bus_id = bus.get("id")
    prefix = f"board {board_id} bus {bus_id!r}"
    ok = True
    if not isinstance(bus_id, str) or not bus_id.strip():
        errors.append(f"board {board_id}: bus id must be a non-empty string")
        return None
    kind = bus.get("kind")
    if kind not in BUS_KINDS:
        errors.append(
            f"{prefix}: kind must be one of {sorted(BUS_KINDS)}, got {kind!r}"
        )
        return None

    if kind == BUS_INTERNAL_PWM:
        channels = bus.get("channels", INTERNAL_PWM_MAX_CHANNELS)
        if not _is_int(channels) or not 1 <= channels <= INTERNAL_PWM_MAX_CHANNELS:
            errors.append(
                f"{prefix}: channels must be an integer in 1..{INTERNAL_PWM_MAX_CHANNELS}"
            )
            ok = False
    else:
        channels = PCA9685_CHANNELS
        if "channels" in bus and bus["channels"] != PCA9685_CHANNELS:
            errors.append(f"{prefix}: a PCA9685 has {PCA9685_CHANNELS} channels")
            ok = False
        address = bus.get("address", PCA9685_DEFAULT_ADDRESS)
        if (
            not _is_int(address)
            or not PCA9685_ADDRESS_MIN <= address <= PCA9685_ADDRESS_MAX
        ):
            errors.append(
                f"{prefix}: address must be an integer in "
                f"0x{PCA9685_ADDRESS_MIN:02X}..0x{PCA9685_ADDRESS_MAX:02X}"
            )
            ok = False
        freq = bus.get("frequency_hz", SERVO_FREQUENCY_DEFAULT)
        if (
            isinstance(freq, bool)
            or not isinstance(freq, (int, float))
            or not PCA9685_FREQUENCY_MIN <= freq <= PCA9685_FREQUENCY_MAX
        ):
            errors.append(
                f"{prefix}: frequency_hz must be in "
                f"{PCA9685_FREQUENCY_MIN}..{PCA9685_FREQUENCY_MAX}"
            )
            ok = False
        for key in ("sda", "scl"):
            if key in bus and (not _is_int(bus[key]) or bus[key] < 0):
                errors.append(f"{prefix}: {key} must be a non-negative GPIO number")
                ok = False
    return channels if ok else None


def board_buses(
    board_id: str, board: dict[str, Any], errors: list[str]
) -> list[dict[str, Any]] | None:
    """
    Validate ``board['buses']``; return the buses with their ``offset``, or None.

    ``offset`` is the number of channels in the buses before this one, so the
    board-wide ``physical_pin`` of channel ``c`` on the bus is ``offset + c``.
    """
    buses = board.get("buses")
    if buses is None:
        return None
    if not isinstance(buses, list) or not buses:
        errors.append(f"board {board_id}: buses must be a non-empty list")
        return None
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    offset = 0
    n_before = len(errors)
    for bus in buses:
        channels = _validate_bus(board_id, bus, errors)
        if channels is None:
            continue
        if bus["id"] in seen:
            errors.append(f"board {board_id}: duplicate bus id {bus['id']!r}")
            continue
        seen.add(bus["id"])
        out.append({**bus, "channels": channels, "offset": offset})
        offset += channels
    addresses = [
        b.get("address", PCA9685_DEFAULT_ADDRESS)
        for b in out
        if b["kind"] == BUS_I2C_PCA9685
    ]
    if len(set(addresses)) != len(addresses):
        errors.append(f"board {board_id}: two PCA9685 buses share an I2C address")
    if len([b for b in out if b["kind"] == BUS_INTERNAL_PWM]) > 1:
        errors.append(f"board {board_id}: at most one internal_pwm bus")
    return out if len(errors) == n_before else None


def expand_buses(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """
    Return a copy of *data* with ``physical_pin`` and slots derived from buses.

    Boards without ``buses`` and actuators without ``bus`` pass through
    unchanged. Errors are returned, not raised, so the caller can report them
    together with the rest of the validation.
    """
    errors: list[str] = []
    out = copy.deepcopy(data)
    boards = out.get("boards")
    if not isinstance(boards, dict):
        return out, errors

    layout: dict[str, dict[str, dict[str, Any]]] = {}
    for board_id, board in boards.items():
        if not isinstance(board, dict):
            continue
        resolved = board_buses(board_id, board, errors)
        if resolved is None:
            continue
        total = sum(b["channels"] for b in resolved)
        if "internal_servo_slots" in board and board["internal_servo_slots"] != total:
            errors.append(
                f"board {board_id}: internal_servo_slots {board['internal_servo_slots']!r} "
                f"does not match the {total} channels of its buses"
            )
        board["internal_servo_slots"] = total
        layout[board_id] = {b["id"]: b for b in resolved}

    actuators = out.get("actuators")
    if not isinstance(actuators, list):
        return out, errors
    used: dict[tuple[str, int], str] = {}
    for actuator in actuators:
        if not isinstance(actuator, dict) or "bus" not in actuator:
            continue
        aid = actuator.get("id", "<unknown>")
        board_id = actuator.get("board")
        buses = layout.get(board_id)
        if buses is None:
            board = boards.get(board_id)
            if isinstance(board, dict) and "buses" not in board:
                errors.append(f"actuator {aid}: board {board_id} declares no buses")
            continue
        bus = buses.get(actuator["bus"])
        if bus is None:
            errors.append(
                f"actuator {aid}: unknown bus {actuator['bus']!r} on board {board_id}"
            )
            continue
        channel = actuator.get("channel")
        if not _is_int(channel) or not 1 <= channel <= bus["channels"]:
            errors.append(
                f"actuator {aid}: channel must be an integer in 1..{bus['channels']} "
                f"on bus {bus['id']!r}"
            )
            continue
        pin = bus["offset"] + channel
        if "physical_pin" in actuator and actuator["physical_pin"] != pin:
            errors.append(
                f"actuator {aid}: physical_pin {actuator['physical_pin']!r} does not match "
                f"bus {bus['id']!r} channel {channel} (pin {pin})"
            )
        actuator["physical_pin"] = pin
        if actuator.get("enabled") is True:
            key = (board_id, pin)
            if key in used:
                errors.append(
                    f"actuator {aid}: bus {bus['id']!r} channel {channel} "
                    f"already driven by {used[key]}"
                )
            used[key] = aid
    return out, errors


def locate_pin(buses: list[dict[str, Any]], pin: int) -> tuple[dict[str, Any], int]:
    for bus in buses:
        if bus["offset"] < pin <= bus["offset"] + bus["channels"]:
            return bus, pin - bus["offset"]
    raise ValueError(f"physical_pin {pin} is outside every bus")

# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

import math
import sys

from lucy_calibration.rules.ticks import CENTRE_TICKS
from lucy_calibration.rules.ticks import TICKS_PER_TURN
import serial

if sys.platform == "win32":
    PORT_ERRORS: tuple[type[Exception], ...] = (OSError,)
else:
    import termios

    PORT_ERRORS = (OSError, termios.error)

USB_VID = 0x1A86
USB_PID = 0x55D3
BAUD_RATE = 1_000_000
READ_TIMEOUT_S = 0.02

BROADCAST_ID = 0xFE
WRITE = 0x03
SYNC_READ = 0x82
REG_MIN_LIMIT = 0x09
REG_MAX_LIMIT = 0x0B
REG_HOMING_OFFSET = 0x1F
REG_TORQUE_ENABLE = 0x28
REG_PRESENT_POSITION = 0x38
STATUS_LEN = 8


def checksum(body) -> int:
    return ~sum(body) & 0xFF


def frame(servo_id: int, instruction: int, params) -> bytes:
    body = [servo_id, len(params) + 2, instruction, *params]
    return bytes([0xFF, 0xFF, *body, checksum(body)])


def sync_read_request(register: int, ids) -> bytes:
    return frame(BROADCAST_ID, SYNC_READ, [register, 2, *ids])


def parse_words(data: bytes, ids) -> dict[int, int]:
    found = {}
    i = data.find(b"\xff\xff")
    while 0 <= i <= len(data) - STATUS_LEN:
        packet = data[i : i + STATUS_LEN]
        if packet[2] in ids and packet[3] == 4 and checksum(packet[2:7]) == packet[7]:
            found[packet[2]] = packet[5] | packet[6] << 8
            i = data.find(b"\xff\xff", i + STATUS_LEN)
        else:
            i = data.find(b"\xff\xff", i + 1)
    return found


def ticks_to_joint(ticks: float) -> float:
    return (ticks - CENTRE_TICKS) * 2.0 * math.pi / TICKS_PER_TURN


def actuator_mappings(active: dict) -> dict[int, tuple[float, float, float]]:
    """Each follower servo's (offset, direction, scale) from active.yaml, by servo id."""
    mappings = {}
    for actuator in active.get("actuators") or []:
        try:
            mappings[int(actuator["physical_pin"])] = (
                float(actuator.get("offset", math.pi)),
                float(actuator.get("direction", 1)),
                float(actuator.get("scale", 1)),
            )
        except (KeyError, TypeError, ValueError):
            continue
    return mappings


def follower_ticks_to_joint(
    ticks: float, mapping: tuple[float, float, float] | None
) -> float:
    """URDF joint radians, with the follower's own offset trim, as the control panel maps it."""
    if mapping is None:
        return ticks_to_joint(ticks)
    offset, direction, scale = mapping
    return (ticks * 2.0 * math.pi / TICKS_PER_TURN - offset) * direction * scale


def to_follower_ticks(
    ticks: int, leader: tuple[int, int], follower: tuple[int, int], gripper: bool
) -> float:
    (leader_min, leader_max), (follower_min, follower_max) = leader, follower
    if gripper:
        span = max(leader_max - leader_min, 1)
        share = min(max((ticks - leader_min) / span, 0.0), 1.0)
        return follower_min + share * (follower_max - follower_min)
    return ticks - (leader_min + leader_max) / 2 + (follower_min + follower_max) / 2


def follower_serials(bindings: dict) -> set[str]:
    known = [bindings.get("selected_adapter"), *(bindings.get("adapters") or {})]
    return {str(s) for s in known if s} - {str(bindings.get("leader_adapter") or "")}


def find_leader(
    ports,
    followers: set[str],
    *,
    assigned: str = "",
    held: set[str] = frozenset(),
    open_serial: str = "",
) -> tuple[str | None, str]:
    arms = [p for p in ports if p.vid == USB_VID and p.pid == USB_PID]
    if assigned:
        mine = [p for p in arms if p.serial_number == assigned]
        if not mine:
            return None, f"waiting for the leader arm (USB {assigned})"
        if assigned in held:
            return None, "the leader arm is being calibrated"
        return mine[0].device, ""
    if not open_serial or not any(p.serial_number == open_serial for p in arms):
        if not arms:
            return None, "waiting for a SO-101 leader arm on USB"
        return None, (
            "no follower arm is open: choose the follower and the leader in the "
            "control panel's Calibrate tab"
        )
    leaders = [
        p for p in arms if p.serial_number not in followers | held | {open_serial}
    ]
    if len(leaders) == 1:
        return leaders[0].device, ""
    if leaders:
        return None, (
            f"{len(leaders)} SO-101 arms Lucy does not know are plugged in: plug in only the "
            "leader, or choose the follower in the control panel's Calibrate tab"
        )
    if arms:
        return None, "only the follower arm is plugged in: waiting for the leader arm"
    return None, "waiting for a SO-101 leader arm on USB"


class LeaderArm:

    def __init__(self, device: str, ids) -> None:
        self._ids = list(ids)
        self._port = serial.Serial(
            device, BAUD_RATE, timeout=READ_TIMEOUT_S, exclusive=True
        )
        self._port.write(frame(BROADCAST_ID, WRITE, [REG_TORQUE_ENABLE, 0]))

    def _read(self, register: int) -> dict[int, int]:
        try:
            self._port.reset_input_buffer()
            self._port.write(sync_read_request(register, self._ids))
            data = self._port.read(STATUS_LEN * len(self._ids))
        except PORT_ERRORS as e:
            raise serial.SerialException(str(e)) from e
        return parse_words(data, self._ids)

    def calibrated(self) -> bool:
        offsets = self._read(REG_HOMING_OFFSET)
        return len(offsets) == len(self._ids) and any(offsets.values())

    def ranges(self) -> dict[int, tuple[int, int]]:
        low, high = self._read(REG_MIN_LIMIT), self._read(REG_MAX_LIMIT)
        return {i: (low[i], high[i]) for i in self._ids if i in low and i in high}

    def read_ticks(self) -> dict[int, int]:
        raw = self._read(REG_PRESENT_POSITION)
        return {i: -(v & 0x7FFF) if v & 0x8000 else v for i, v in raw.items()}

    def close(self) -> None:
        try:
            self._port.close()
        except (*PORT_ERRORS, serial.SerialException):
            pass

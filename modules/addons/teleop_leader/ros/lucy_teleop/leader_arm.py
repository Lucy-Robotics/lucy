# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


from __future__ import annotations

import json
import math
import subprocess

from lucy_calibration.rules.ticks import CENTRE_TICKS
from lucy_calibration.rules.ticks import TICKS_PER_TURN
from ros2run.api import get_executable_path

USB_VID = 0x1A86
USB_PID = 0x55D3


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


def firmware_path() -> str:
    path = get_executable_path(
        package_name="lucy_leader_firmware", executable_name="leader-firmware"
    )
    if path is None:
        raise LookupError("leader-firmware is not built")
    return path


class LeaderArm:
    def __init__(self, usb_serial: str) -> None:
        self._firmware = subprocess.Popen(
            [firmware_path(), usb_serial],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )

    def _ask(self, request: bytes) -> dict:
        self._firmware.stdin.write(request + b"\n")
        self._firmware.stdin.flush()
        answer = self._firmware.stdout.readline()
        if not answer:
            raise ConnectionError("its reader stopped")
        return {int(i): value for i, value in json.loads(answer).items()}

    def calibration(self) -> dict[int, tuple[int, int, int]]:
        return {i: tuple(v) for i, v in self._ask(b"calibration").items()}

    def read_ticks(self) -> dict[int, int]:
        return self._ask(b"ticks")

    def close(self) -> None:
        self._firmware.kill()
        self._firmware.communicate()

# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only


"""Why a leader arm must not be followed."""

from __future__ import annotations

from lucy_calibration.rules.ticks import TICKS_PER_TURN

MAX_TICK = TICKS_PER_TURN - 1
OUTSIDE_MARGIN_TICKS = 300
CHECK_SERVO = (
    "no answer, or a faulty position sensor. Check its cable and power, then close and "
    "open LEADER. If it comes back, replace the servo"
)
CALIBRATE_AGAIN = (
    "Calibrate the leader arm again, in the Calibrate tab or with "
    "lerobot-calibrate --teleop.type=so101_leader"
)


def calibration_problem(joint: dict, offset: int, low: int, high: int) -> str:
    """Why a leader servo's stored calibration cannot be used, or '' when it can."""
    homed_full_turn = bool(joint.get("full_turn") and offset)
    if high > MAX_TICK or ((low, high) == (0, MAX_TICK) and not homed_full_turn):
        return f"{joint['name']} is not calibrated (limits {low} to {high})"
    if high - low < joint["min_span"]:
        return (
            f"{joint['name']} has an unusable calibrated range ({low} to {high}, "
            f"at least {joint['min_span']} ticks expected)"
        )
    return ""


def outside_problem(joint: dict, ticks: int, low: int, high: int) -> str:
    """Why a servo's position contradicts its calibrated range, or '' when it fits."""
    margin = OUTSIDE_MARGIN_TICKS
    if joint.get("full_turn") or low - margin <= ticks <= high + margin:
        return ""
    return (
        f"{joint['name']} reads {ticks}, outside its calibrated range ({low} to {high})"
    )


class LeaderHealth:
    """Checks a leader arm against its robot's joints. Every check says '' when healthy."""

    def __init__(self, profile: dict[int, dict]) -> None:
        self._profile = profile

    def unread_problem(self, values: dict, what: str = "") -> str:
        unread = ", ".join(
            str(joint["name"]) for i, joint in self._profile.items() if i not in values
        )
        return (
            f"cannot read {what}the leader arm's {unread}: {CHECK_SERVO}"
            if unread
            else ""
        )

    def calibration_problem(self, stored: dict[int, tuple[int, int, int]]) -> str:
        return _not_followed(
            calibration_problem(joint, *stored[i]) for i, joint in self._profile.items()
        )

    def position_problem(
        self, ticks: dict[int, int], limits: dict[int, tuple[int, int]]
    ) -> str:
        return _not_followed(
            outside_problem(joint, ticks[i], *limits[i])
            for i, joint in self._profile.items()
        )


def _not_followed(problems) -> str:
    found = "; ".join(p for p in problems if p)
    return f"not following the leader arm: {found}. {CALIBRATE_AGAIN}" if found else ""

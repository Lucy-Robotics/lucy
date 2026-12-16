# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from typing import Sequence

from lucy_teleop_gamepad.controls import Controls
from lucy_teleop_gamepad.controls import held
from lucy_teleop_gamepad.controls import pressed
from lucy_teleop_gamepad.controls import step_speed_scale
from lucy_teleop_gamepad.gamepad_mapping import command_from_axes
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import STOP


@dataclass(frozen=True)
class JoyOutcome:
    drive: DriveCommand | None = None
    unlock: bool = False
    status_changed: bool = False
    navigation_request: bool | None = None


class DriveSession:
    def __init__(self, controls: Controls, limits: DriveLimits) -> None:
        self.controls = controls
        self.limits = limits
        self.enabled = False
        self.deadman = False
        self._driving = False
        self._buttons: list[int] = []

    def disable(self) -> DriveCommand:
        self.enabled = False
        self._driving = False
        return STOP

    def set_controls(self, controls: Controls) -> DriveCommand | None:
        self.controls = controls
        # A new mapping under the driver's hands could move the car unexpectedly.
        return self.disable() if self.enabled else None

    def on_joy(
        self, buttons: Sequence[int], axes: Sequence[float], navigation_enabled: bool
    ) -> JoyOutcome:
        previous, self._buttons = self._buttons, list(buttons)
        controls = self.controls
        deadman = held(buttons, controls.deadman)
        status_changed = deadman != self.deadman
        self.deadman = deadman
        if pressed(previous, buttons, controls.stop):
            return JoyOutcome(
                drive=self.disable(),
                unlock=deadman,
                status_changed=True,
                navigation_request=False if navigation_enabled else None,
            )
        navigation_request = None
        if self.enabled:
            steps = pressed(previous, buttons, controls.speed_up) - pressed(
                previous, buttons, controls.speed_down
            )
            if steps:
                scale = step_speed_scale(self.limits.speed_scale, steps)
                self.limits = replace(self.limits, speed_scale=scale)
                status_changed = True
            if pressed(previous, buttons, controls.navigation_toggle):
                navigation_request = not navigation_enabled
        command = command_from_axes(axes, controls, self.limits)
        # Sticks at rest publish nothing, so navigation drives under the same deadman lock.
        driving = self.enabled and deadman and command != STOP
        drive = command if driving else STOP if self._driving else None
        self._driving = driving
        return JoyOutcome(drive, deadman, status_changed, navigation_request)

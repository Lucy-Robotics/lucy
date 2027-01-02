# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from typing import Sequence

from lucy_teleop_gamepad.controls import held
from lucy_teleop_gamepad.controls import pressed
from lucy_teleop_gamepad.controls import step_speed_scale
from lucy_teleop_gamepad.gamepad_mapping import boost_from_axes
from lucy_teleop_gamepad.gamepad_mapping import command_from_axes
from lucy_teleop_gamepad.gamepad_mapping import Controls
from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import STOP
from lucy_teleop_gamepad.joy_sources import CAR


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
        self.boosting = False
        self._driving: DriveCommand | None = None
        self._driving_source: str | None = None
        self._buttons: dict[str, list[int]] = {}
        self._awaiting_release = True

    def arm(self) -> None:
        self.enabled = True
        self._awaiting_release = True

    def disable(self) -> DriveCommand:
        self.enabled = False
        return self._halt()

    def _halt(self) -> DriveCommand:
        self.boosting = False
        self._driving = None
        self._awaiting_release = True
        return STOP

    def set_controls(self, controls: Controls) -> DriveCommand | None:
        self.controls = controls
        # A new mapping under the driver's hands could move the car unexpectedly.
        return self._halt() if self.enabled else None

    def tick(self, active: str | None) -> DriveCommand | None:
        """Repeat the last command while its source is active, else stop once."""
        if self._driving is None or self._driving_source == active:
            return self._driving
        self._driving = None
        self.deadman = False
        self.boosting = False
        return STOP

    def on_joy(
        self,
        buttons: Sequence[int],
        axes: Sequence[float],
        navigation_enabled: bool,
        source: str = CAR,
        active: bool = True,
    ) -> JoyOutcome:
        previous = self._buttons.get(source, [])
        self._buttons[source] = list(buttons)
        controls = self.controls
        deadman = held(buttons, controls.deadman)
        status_changed = False
        if active:
            status_changed = deadman != self.deadman
            self.deadman = deadman
        if pressed(previous, buttons, controls.stop):
            return JoyOutcome(
                drive=self._halt(),
                unlock=deadman,
                status_changed=True,
                navigation_request=False if navigation_enabled else None,
            )
        if not active:
            return JoyOutcome(unlock=deadman)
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
        if not deadman:
            self._awaiting_release = False
        driving = self.enabled and deadman and not self._awaiting_release
        boosting = driving and boost_from_axes(
            axes, controls, held(buttons, controls.boost), self.boosting
        )
        status_changed = status_changed or boosting != self.boosting
        self.boosting = boosting
        command = command_from_axes(axes, controls, self.limits, boosting)
        # Sticks at rest publish nothing, so navigation drives under the same deadman lock.
        driving = driving and command != STOP
        drive = command if driving else STOP if self._driving is not None else None
        self._driving = command if driving else None
        self._driving_source = source
        return JoyOutcome(drive, deadman, status_changed, navigation_request)

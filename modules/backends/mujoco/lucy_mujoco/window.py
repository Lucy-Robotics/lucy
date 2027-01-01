# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import time

from lucy_mujoco.simulation import Simulation
import mujoco.viewer

FRAME_S = 1 / 60


class Window:

    def __init__(self, simulation: Simulation) -> None:
        self._viewer = mujoco.viewer.launch_passive(
            simulation.model, simulation.data, show_left_ui=False, show_right_ui=False
        )
        simulation.mouse = self._viewer.perturb
        self._next_frame = 0.0

    def refresh(self) -> None:
        now = time.monotonic()
        if now >= self._next_frame and self._viewer.is_running():
            self._next_frame = now + FRAME_S
            self._viewer.sync()

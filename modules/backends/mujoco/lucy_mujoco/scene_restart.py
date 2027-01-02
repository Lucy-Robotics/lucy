# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import mujoco
import numpy as np

NEAR_RAD = 0.035
ARRIVED_RAD = 0.06
SETTLED_RAD = 0.005
TIME_TO_SET_OFF_S = 0.3
STILL_RAD_PER_S = 0.1


class SceneRestart:
    """
    Start the scene again when the robot is sent back to its start pose.

    Once the joints are there, or an object blocks them, all stays in place until the goals
    settle: a joint still a few degrees away would push the object.
    """

    def __init__(
        self, data: mujoco.MjData, angle_index: np.ndarray, dofs: np.ndarray
    ) -> None:
        self._data = data
        self._angle_index = angle_index
        self._dofs = dofs
        self._start = data.qpos.copy()
        self._is_over = True
        self._sent_at: float | None = None

    def follow(self, goals: np.ndarray, released: np.ndarray) -> None:
        home = self._start[self._angle_index]
        goal_distance = np.abs(goals - home).max()
        if released.any() or goal_distance > NEAR_RAD:
            self._is_over, self._sent_at = False, None
            return
        if self._is_over:
            return
        if self._sent_at is None:
            self._sent_at = self._data.time
        distance = np.abs(self._data.qpos[self._angle_index] - home).max()
        is_still = np.abs(self._data.qvel[self._dofs]).max() < STILL_RAD_PER_S
        is_blocked = is_still and self._data.time - self._sent_at > TIME_TO_SET_OFF_S
        if distance < ARRIVED_RAD or is_blocked:
            self._data.qpos[:] = self._start
            self._data.qvel[:] = 0
            self._is_over = goal_distance < SETTLED_RAD

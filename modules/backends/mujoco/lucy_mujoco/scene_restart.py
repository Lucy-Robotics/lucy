# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import mujoco
import numpy as np

SAME_GOAL_RAD = 0.005
ARRIVED_RAD = 0.06
PATIENCE_S = 1.5


class SceneRestart:
    """Put the objects back in place when the robot is sent to its start pose."""

    def __init__(
        self, model: mujoco.MjModel, data: mujoco.MjData, angle_index: np.ndarray
    ) -> None:
        self._data = data
        self._angle_index = angle_index
        self._start = data.qpos.copy()
        free = model.jnt_type == mujoco.mjtJoint.mjJNT_FREE
        self._objects = np.add.outer(model.jnt_qposadr[free], np.arange(7)).ravel()
        self._object_dofs = np.add.outer(model.jnt_dofadr[free], np.arange(6)).ravel()
        self._is_due = False
        self._sent_at: float | None = None

    def follow(self, goals: np.ndarray, released: np.ndarray) -> None:
        home = self._start[self._angle_index]
        if released.any() or np.abs(goals - home).max() > SAME_GOAL_RAD:
            self._is_due, self._sent_at = True, None
            return
        if not self._is_due:
            return
        if self._sent_at is None:
            self._sent_at = self._data.time
        angles = self._data.qpos[self._angle_index]
        if np.abs(angles - home).max() < ARRIVED_RAD:
            self._data.qpos[self._objects] = self._start[self._objects]
            self._data.qvel[self._object_dofs] = 0
        elif self._data.time - self._sent_at > PATIENCE_S:  # An object blocks the way.
            self._data.qpos[:] = self._start
            self._data.qvel[:] = 0
        else:
            return
        self._is_due = False

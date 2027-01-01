# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_mujoco.simulation import Simulation
import mujoco
import numpy as np

STRENGTH_NM = 1.5
PULL_NM_PER_RAD = 6.0
GRIP_NM_S_PER_RAD = 1e5


class Hand:
    """Holds the limp arm by the body selected in the window, and turns its joint to the mouse."""

    def __init__(self, simulation: Simulation) -> None:
        self._simulation = simulation
        model = simulation.model
        self._joints = model.actuator_trnid[:, 0]
        self._dofs = model.jnt_dofadr[self._joints]
        self._bodies = model.jnt_bodyid[self._joints]

    def hold(self, torque_on: np.ndarray) -> None:
        simulation = self._simulation
        simulation.data.xfrc_applied[:] = 0
        simulation.data.qfrc_applied[:] = 0
        mouse = simulation.mouse
        if mouse.select <= 0:
            return
        gripped = ~torque_on
        if mouse.active:
            pulled = self._bodies == mouse.select
            for joint, dof in zip(self._joints[pulled], self._dofs[pulled]):
                pull = PULL_NM_PER_RAD * self._angle_to_the_mouse(joint)
                simulation.data.qfrc_applied[dof] = np.clip(
                    pull, -STRENGTH_NM, STRENGTH_NM
                )
            gripped &= ~pulled
        simulation.model.dof_damping[self._dofs[gripped]] = GRIP_NM_S_PER_RAD

    def _angle_to_the_mouse(self, joint: int) -> float:
        data, mouse = self._simulation.data, self._simulation.mouse
        axis, center = data.xaxis[joint], data.xanchor[joint]
        turned = np.zeros(3)
        mujoco.mju_rotVecQuat(turned, mouse.localpos, data.xquat[mouse.select])
        grabbed = data.xpos[mouse.select] + turned - center
        target = mouse.refselpos - center
        return np.arctan2(
            axis @ np.cross(grabbed, target),
            grabbed @ target - (axis @ grabbed) * (axis @ target),
        )

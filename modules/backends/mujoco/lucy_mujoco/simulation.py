# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""A robot simulated with physics, driven servo by servo."""

from __future__ import annotations

from lucy_mujoco.scene import build_model
from lucy_mujoco.servo_group import servo_groups
from lucy_mujoco.servo_group import ServoGroup
import mujoco
import numpy as np


class Simulation:

    def __init__(self, urdf_xml: str) -> None:
        self.groups = servo_groups(urdf_xml)
        self.model = build_model(
            urdf_xml,
            {
                joint: motor
                for group in self.groups
                for joint, motor in zip(group.joints, group.motors)
            },
        )
        self.data = mujoco.MjData(self.model)
        self._gains = self.model.actuator_gainprm.copy()
        self._biases = self.model.actuator_biasprm.copy()
        self._angle_index = self.model.jnt_qposadr[self.model.actuator_trnid[:, 0]]
        self._servos = {}
        first = 0
        for group in self.groups:
            servos = slice(first, first + len(group.joints))
            self._servos[group.node] = servos
            first = servos.stop
            self.data.qpos[self._angle_index[servos]] = group.joint_angles(
                group.default
            )
            self.command(group, group.default, np.zeros(len(group.joints), dtype=bool))
        mujoco.mj_forward(self.model, self.data)

    @property
    def time_s(self) -> float:
        return self.data.time

    def command(
        self, group: ServoGroup, servo_angles: np.ndarray, torque_on: np.ndarray
    ) -> None:
        """Set the goal of each servo; one without torque is limp, held by friction only."""
        servos = self._servos[group.node]
        self.data.ctrl[servos] = group.joint_angles(servo_angles)
        self.model.actuator_gainprm[servos] = self._gains[servos] * torque_on[:, None]
        self.model.actuator_biasprm[servos] = self._biases[servos] * torque_on[:, None]

    def advance_to(self, time_s: float) -> None:
        while self.data.time < time_s:
            mujoco.mj_step(self.model, self.data)

    def servo_angles(self, group: ServoGroup) -> np.ndarray:
        index = self._angle_index[self._servos[group.node]]
        return group.servo_angles(self.data.qpos[index])

    def servo_torques(self, group: ServoGroup) -> np.ndarray:
        return group.servo_torques(self.data.actuator_force[self._servos[group.node]])

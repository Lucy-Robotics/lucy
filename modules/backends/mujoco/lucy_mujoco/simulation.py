# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import xml.etree.ElementTree as ET

from lucy_mujoco.scene import build_model
from lucy_mujoco.scene import released_dynamics
from lucy_mujoco.scene import stall_and_no_load_amps
from lucy_mujoco.scene_restart import SceneRestart
from lucy_mujoco.servo_group import servo_groups
from lucy_mujoco.servo_group import ServoGroup
import mujoco
import numpy as np

# A slider moves the goal in small jumps, and each one asks for the full torque for an instant.
TORQUE_AVERAGE_S = 0.2


class Simulation:

    def __init__(self, urdf_xml: str) -> None:
        self.groups = servo_groups(urdf_xml)
        self.model = build_model(urdf_xml, self.groups)
        self.data = mujoco.MjData(self.model)
        self._gains = self.model.actuator_gainprm.copy()
        self._biases = self.model.actuator_biasprm.copy()
        self._angle_index = self.model.jnt_qposadr[self.model.actuator_trnid[:, 0]]
        self._amps = np.array(
            [
                stall_and_no_load_amps(actuator_model)
                for group in self.groups
                for actuator_model in group.actuator_models
            ]
        ).reshape(-1, 2)
        self._dofs = self.model.jnt_dofadr[self.model.actuator_trnid[:, 0]]
        self._damping = self.model.dof_damping[self._dofs].copy()
        self._friction = self.model.dof_frictionloss[self._dofs].copy()
        released_damping, self._moving_friction, self._moving_speed = np.array(
            [
                released_dynamics(actuator_model, gain)
                for group in self.groups
                for actuator_model, gain in zip(group.actuator_models, group.gain)
            ]
        ).reshape(-1, 3).T
        self._released_damping = np.where(
            np.isnan(released_damping), self._damping, released_damping
        )
        self._torques = np.zeros(self.model.nu)
        self._released = np.ones(self.model.nu, dtype=bool)
        self._restart = None
        self._is_parked = False
        self._servos = {}
        first = 0
        for group in self.groups:
            servos = slice(first, first + len(group.joints))
            self._servos[group.node] = servos
            first = servos.stop
            self.data.qpos[self._angle_index[servos]] = group.joint_angles(
                group.default
            )
            self.release(group)
        for pose in ET.fromstring(urdf_xml).iterfind("lucy_start_pose"):
            for joint, angle in pose.attrib.items():
                self.data.joint(joint).qpos = float(angle)
            joints = self.model.actuator_trnid[:, 0]
            angles = self.data.qpos[self._angle_index]
            self.data.qpos[self._angle_index] = np.where(
                self.model.jnt_limited[joints],
                angles.clip(*self.model.jnt_range[joints].T),
                angles,
            )
            self._is_parked = True
            if (self.model.jnt_type == mujoco.mjtJoint.mjJNT_FREE).any():
                self._restart = SceneRestart(self.data, self._angle_index, self._dofs)
        mujoco.mj_forward(self.model, self.data)

    @property
    def time_s(self) -> float:
        return self.data.time

    def command(
        self, group: ServoGroup, servo_angles: np.ndarray, torque_on: np.ndarray
    ) -> None:
        servos = self._servos[group.node]
        self.data.ctrl[servos] = group.joint_angles(servo_angles)
        self.model.actuator_gainprm[servos] = self._gains[servos] * torque_on[:, None]
        self.model.actuator_biasprm[servos] = self._biases[servos] * torque_on[:, None]
        self._torques[servos] *= torque_on
        self._released[servos] = ~torque_on
        self._is_parked &= not torque_on.any()
        self.model.dof_damping[self._dofs] = np.where(
            self._released, self._released_damping, self._damping
        )

    def release(self, group: ServoGroup) -> None:
        self.command(group, group.default, np.zeros(len(group.joints), dtype=bool))

    def advance_to(self, time_s: float) -> None:
        if self._restart:
            self._restart.follow(self.data.ctrl, self._released)
        share = self.model.opt.timestep / TORQUE_AVERAGE_S
        while self.data.time < time_s:
            self._ease_released_gears()
            mujoco.mj_step(self.model, self.data)
            self._torques += (self.data.actuator_force - self._torques) * share

    def _ease_released_gears(self) -> None:
        """Gears resist more to start than to keep turning: a released arm holds, then drops."""
        if self._is_parked:
            stall_torques = self.model.actuator_forcerange[:, 1]
            self.model.dof_frictionloss[self._dofs] = stall_torques
            return
        is_moving = np.abs(self.data.qvel[self._dofs]) > self._moving_speed
        self.model.dof_frictionloss[self._dofs] = np.where(
            self._released & is_moving, self._moving_friction, self._friction
        )

    def servo_angles(self, group: ServoGroup) -> np.ndarray:
        index = self._angle_index[self._servos[group.node]]
        return group.servo_angles(self.data.qpos[index])

    def servo_torques(self, group: ServoGroup) -> np.ndarray:
        return group.servo_torques(self._torques[self._servos[group.node]])

    def servo_loads(self, group: ServoGroup) -> np.ndarray:
        """Return the share of the stall torque, -1 to 1: what colours the panel's heat map."""
        servos = self._servos[group.node]
        stall_torques = self.model.actuator_forcerange[servos, 1]
        return self._torques[servos] / stall_torques * np.sign(group.gain)

    def servo_currents(self, group: ServoGroup) -> np.ndarray:
        """Reverse read_effort() of the feetech driver, which finds the torque from the current."""
        loads = self.servo_loads(group)
        stall_amps, no_load_amps = self._amps[self._servos[group.node]].T
        return np.sign(loads) * (np.abs(loads) * stall_amps + no_load_amps)

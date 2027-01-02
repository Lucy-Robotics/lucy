# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import xml.etree.ElementTree as ET

from lucy_mujoco.scene import build_model
from lucy_mujoco.scene import firmware_figures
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
        self._friction = self.model.dof_frictionloss[self._dofs].copy()
        servos = [
            servo for group in self.groups for servo in zip(group.actuator_models, group.gain)
        ]
        self._moving_friction, self._moving_speed = (
            np.array([released_dynamics(*servo) for servo in servos]).reshape(-1, 2).T
        )
        self._goal_speed, self._goal_acceleration, self._load_per_rad = (
            np.array([firmware_figures(*servo) for servo in servos]).reshape(-1, 3).T
        )
        self._full_drive_errors = np.nan_to_num(1 / self._load_per_rad, nan=np.inf)
        self._goals = np.zeros(self.model.nu)
        self._ramped_goals = np.zeros(self.model.nu)
        self._speed_limits = self._goal_speed.copy()
        self._ramp_speeds = np.zeros(self.model.nu)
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
            self._is_parked = True
            if (self.model.jnt_type == mujoco.mjtJoint.mjJNT_FREE).any():
                self._restart = SceneRestart(self.data, self._angle_index, self._dofs)
        mujoco.mj_forward(self.model, self.data)

    @property
    def time_s(self) -> float:
        return self.data.time

    def command(
        self,
        group: ServoGroup,
        servo_angles: np.ndarray,
        torque_on: np.ndarray,
        servo_speeds: np.ndarray | float = 0.0,
    ) -> None:
        """Move to the angles, at the speeds for a servo of known firmware: 0 sets no limit."""
        servos = self._servos[group.node]
        waking = self._released[servos] & torque_on
        angles = self.data.qpos[self._angle_index[servos]]
        self._ramped_goals[servos] = np.where(
            waking, angles, self._ramped_goals[servos]
        )
        self._ramp_speeds[servos] *= ~waking
        self._goals[servos] = group.joint_angles(servo_angles)
        is_limited = (servo_speeds > 0) & ~np.isnan(self._load_per_rad[servos])
        self._speed_limits[servos] = np.minimum(
            self._goal_speed[servos],
            np.where(is_limited, servo_speeds * np.abs(group.gain), np.inf),
        )
        self.model.actuator_gainprm[servos] = self._gains[servos] * torque_on[:, None]
        self.model.actuator_biasprm[servos] = self._biases[servos] * torque_on[:, None]
        self._torques[servos] *= torque_on
        self._released[servos] = ~torque_on
        self._is_parked &= not torque_on.any()

    def release(self, group: ServoGroup) -> None:
        self.command(group, group.default, np.zeros(len(group.joints), dtype=bool))

    def advance_to(self, time_s: float) -> None:
        if self._restart:
            self._restart.follow(self._ramped_goals, self._released)
        share = self.model.opt.timestep / TORQUE_AVERAGE_S
        while self.data.time < time_s:
            self._ease_released_gears()
            self._ramp_goals()
            self.data.ctrl = self.data.qpos[self._angle_index] + self._drive_errors()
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

    def _ramp_goals(self) -> None:
        """Move each servo's own goal to the one it received, braking in time to stop on it."""
        step_s = self.model.opt.timestep
        speed_step = self._goal_acceleration * step_s
        error = self._goals - self._ramped_goals
        steps = np.abs(error) / (speed_step * step_s)
        braking_steps = np.floor(np.sqrt(0.25 + 2 * steps) - 0.5)
        speed = (steps / (braking_steps + 1) + braking_steps / 2) * speed_step
        wanted = np.copysign(np.minimum(speed, self._speed_limits), error)
        change = wanted - self._ramp_speeds
        self._ramp_speeds += np.minimum(np.maximum(change, -speed_step), speed_step)
        self._ramped_goals += self._ramp_speeds * step_s

    def _drive_errors(self) -> np.ndarray:
        """Return how far each ramped goal is, up to the error that drives the motor fully."""
        errors = self._ramped_goals - self.data.qpos[self._angle_index]
        return np.clip(errors, -self._full_drive_errors, self._full_drive_errors)

    def servo_angles(self, group: ServoGroup) -> np.ndarray:
        index = self._angle_index[self._servos[group.node]]
        return group.servo_angles(self.data.qpos[index])

    def servo_torques(self, group: ServoGroup) -> np.ndarray:
        return group.servo_torques(self._torques[self._servos[group.node]])

    def servo_loads(self, group: ServoGroup) -> np.ndarray:
        """
        Return the share of the full drive, -1 to 1: what colours the panel's heat map.

        A servo of known firmware drives its motor by its error, whatever torque comes out.
        """
        servos = self._servos[group.node]
        drives = (self._drive_errors() * self._load_per_rad)[servos]
        loads = np.where(
            np.isnan(drives), self._torque_shares(group), drives * ~self._released[servos]
        )
        return loads * np.sign(group.gain)

    def servo_currents(self, group: ServoGroup) -> np.ndarray:
        """Reverse read_effort() of the feetech driver, which finds the torque from the current."""
        shares = self._torque_shares(group) * np.sign(group.gain)
        stall_amps, no_load_amps = self._amps[self._servos[group.node]].T
        return np.sign(shares) * (np.abs(shares) * stall_amps + no_load_amps)

    def _torque_shares(self, group: ServoGroup) -> np.ndarray:
        servos = self._servos[group.node]
        return self._torques[servos] / self.model.actuator_forcerange[servos, 1]

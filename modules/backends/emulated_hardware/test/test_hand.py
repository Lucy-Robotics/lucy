# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_emulated_hardware.hand import Hand
from lucy_mujoco.simulation import Simulation
import mouse
import numpy as np
from one_joint_robot import URDF
import pytest

TICK_S = 0.01


class HeldArm:

    def __init__(self) -> None:
        self.simulation = Simulation(URDF)
        (self.group,) = self.simulation.groups
        self.hand = Hand(self.simulation)
        self.is_torque_on = False

    @property
    def angle(self) -> float:
        return float(self.simulation.data.qpos[0])

    @property
    def limits(self) -> np.ndarray:
        return self.simulation.model.jnt_range[0]

    def grab(self) -> None:
        mouse.grab(self.simulation, joint=0)

    def pull_to(self, angle: float) -> None:
        mouse.drag_to(self.simulation, 0, angle)

    def let_time_pass(self, duration_s: float) -> None:
        held = self.simulation.servo_angles(self.group).copy()
        end_s = self.simulation.time_s + duration_s
        while self.simulation.time_s < end_s:
            torque_on = np.array([self.is_torque_on])
            self.simulation.command(self.group, held, torque_on)
            self.hand.hold(torque_on)
            self.simulation.advance_to(self.simulation.time_s + TICK_S)


@pytest.fixture
def arm():
    return HeldArm()


@pytest.mark.parametrize("stop", [0, 1])
def test_a_pull_past_a_stop_brings_the_joint_to_it(arm, stop):
    arm.grab()
    middle = arm.limits.mean()
    arm.pull_to(middle)
    arm.let_time_pass(3.0)
    arm.pull_to(arm.limits[stop] + (0.3 if stop else -0.3))
    arm.let_time_pass(3.0)
    assert arm.angle == pytest.approx(arm.limits[stop], abs=0.02)


def test_a_grabbed_arm_stays_until_it_is_let_go(arm):
    arm.grab()
    start = arm.angle
    arm.let_time_pass(5.0)
    assert arm.angle == pytest.approx(start, abs=0.005)
    arm.simulation.mouse.select = 0
    arm.let_time_pass(5.0)
    assert abs(arm.angle - start) > 0.1


def test_a_servo_with_its_torque_on_resists_the_pull(arm):
    arm.is_torque_on = True
    start = arm.angle
    arm.grab()
    arm.pull_to(start + 0.5)
    arm.let_time_pass(2.0)
    assert arm.angle == pytest.approx(start, abs=0.1)

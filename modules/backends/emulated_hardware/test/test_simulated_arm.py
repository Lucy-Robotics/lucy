# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import actuators
from lucy_mujoco.simulation import Simulation
import numpy as np
from one_joint_robot import OFFSET
from one_joint_robot import URDF
import pytest
import yaml

pytest.importorskip("termios", reason="Windows has no pseudo-terminal")
from lucy_emulated_hardware import simulated_arm  # noqa: E402, I100, I202

FEETECH = (
    Path(__file__).resolve().parents[3] / "drivers/control_chain/feetech/actuators.yaml"
)
STILL_TICKS = 6


@pytest.fixture
def plug_in(monkeypatch, tmp_path):
    drivers = yaml.safe_load(FEETECH.read_text(encoding="utf-8"))
    monkeypatch.setattr(actuators, "catalogue", lambda: drivers)
    uncalibrated = '<param name="offset">0</param><param name="default">0.5</param>'
    urdf = URDF.replace(
        f'<param name="offset">{OFFSET}</param>',
        f'<param name="actuator_model">sts3215/12v_345</param>{uncalibrated}',
    )
    return lambda: simulated_arm.SimulatedArm(Simulation(urdf), tmp_path / "memory")


@pytest.fixture
def arm(plug_in):
    return plug_in()


def position(arm) -> int:
    return int(arm.servos.words(simulated_arm.PRESENT_POSITION)[0])


def hold(arm, goal: int) -> None:
    arm.servos.set_words(simulated_arm.GOAL_POSITION, np.array([goal]))
    arm.servos.memory[:, simulated_arm.TORQUE_ENABLE] = 1


def test_the_arm_stays_where_it_is_when_its_torque_comes_on(arm):
    start = position(arm)
    hold(arm, start)
    arm.follow_registers(2.0)
    assert position(arm) == pytest.approx(start, abs=STILL_TICKS)


def test_the_arm_keeps_holding_once_nobody_talks_to_it_and_falls_without_torque(arm):
    goal = position(arm) + 300
    hold(arm, goal)
    for time_s in (2.0, 30.0):
        arm.follow_registers(time_s)
        assert position(arm) == pytest.approx(goal, abs=STILL_TICKS)
    arm.servos.memory[:, simulated_arm.TORQUE_ENABLE] = 0
    arm.follow_registers(32.0)
    assert abs(position(arm) - goal) > 100


def test_a_new_homing_offset_changes_what_the_servo_reads_not_where_it_is(arm):
    start = position(arm)
    homing = arm.servos.words(simulated_arm.HOMING_OFFSET)
    arm.servos.set_words(simulated_arm.HOMING_OFFSET, homing + 100)
    hold(arm, start - 100)
    arm.follow_registers(2.0)
    assert position(arm) == pytest.approx(start - 100, abs=STILL_TICKS)
    turned = arm._simulation.servo_angles(arm._group)[0] / simulated_arm.RAD_PER_TICK
    assert turned + 2048 == pytest.approx(start, abs=STILL_TICKS)


def test_an_arm_plugged_in_again_reads_the_same_place_as_before(arm, plug_in):
    before = position(arm)
    homing = arm.servos.words(simulated_arm.HOMING_OFFSET)
    arm.servos.set_words(simulated_arm.HOMING_OFFSET, homing + 100)
    arm.follow_registers(0.0)
    again = plug_in()
    assert position(again) == pytest.approx(before - 100, abs=STILL_TICKS)
    assert again.servos.words(simulated_arm.GOAL_POSITION)[0] == position(again)


def test_the_calibration_stored_in_the_arm_spans_the_travel_of_its_joint(arm):
    low = arm.servos.words(simulated_arm.MIN_LIMIT)[0]
    high = arm.servos.words(simulated_arm.MAX_LIMIT)[0]
    assert high - low == pytest.approx(3.0 / simulated_arm.RAD_PER_TICK, abs=1)
    assert low < position(arm) < high


def test_the_port_is_there_only_while_the_arm_is_plugged_in(tmp_path):
    with simulated_arm.plugged_in(tmp_path / "arm", "SIMULATED-ARM"):
        assert (tmp_path / "arm/port").is_char_device()
        serial = (tmp_path / "arm/port.serial").read_text(encoding="utf-8")
        assert serial == "SIMULATED-ARM"
    assert not (tmp_path / "arm/port").exists()

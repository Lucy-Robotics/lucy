# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import math
from pathlib import Path
import re
import threading
import time

from lucy_mujoco.bridge import run
from lucy_mujoco.controller_link import CONTROLLER_TIMEOUT_S
from lucy_mujoco.simulation import Simulation
from one_joint_robot import URDF
import pytest

TIMEOUT_S = 10.0
HARDWARE_BRIDGE = (
    Path(__file__).resolve().parents[2] / "hardware/common/host/src/bridge_link.rs"
)
CLOSE_RAD = 0.01


def wait_until(condition) -> bool:
    deadline = time.monotonic() + TIMEOUT_S
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


@pytest.fixture
def stop():
    return threading.Event()


@pytest.fixture
def simulation():
    return Simulation(URDF)


@pytest.fixture
def bridge(simulation, stop, hardware_interface):
    thread = threading.Thread(
        target=run, args=(simulation, stop, lambda: None), daemon=True
    )
    thread.start()
    yield thread
    stop.set()
    thread.join(TIMEOUT_S)


@pytest.fixture
def linked(bridge, hardware_interface):
    hardware_interface.initialise()
    hardware_interface.start_controller()
    assert wait_until(lambda: hardware_interface.table["link_state"] == 1)
    return hardware_interface


def test_a_servo_with_torque_reaches_its_goal_and_holds_it_against_gravity(linked):
    linked.command(-0.8, torque_on=True)
    assert wait_until(lambda: abs(linked.joint_angle() + 0.8) < CLOSE_RAD)
    time.sleep(0.5)
    assert linked.joint_angle() == pytest.approx(-0.8, abs=CLOSE_RAD)
    assert abs(linked.table["efforts"][0]) > 0.5


def test_a_servo_without_torque_falls_whatever_its_goal(linked):
    linked.command(-0.8, torque_on=True)
    assert wait_until(lambda: abs(linked.joint_angle() + 0.8) < CLOSE_RAD)
    linked.command(-0.8, torque_on=False)
    assert wait_until(lambda: linked.joint_angle() > 1.0)
    assert linked.table["efforts"][0] == 0.0


def test_the_heartbeat_keeps_going_and_the_servos_report_a_supply(linked):
    beat = int(linked.table["heartbeat"])
    assert wait_until(lambda: linked.table["heartbeat"] > beat + 5)
    assert linked.table["voltages"][0] > 0.0


def test_a_holding_servo_reports_its_load_but_no_temperature(linked):
    linked.command(-0.8, torque_on=True)
    assert wait_until(lambda: abs(linked.table["loads"][0]) > 0.05)
    assert math.isnan(linked.table["temperatures"][0])


def test_the_leftover_of_a_dead_controller_is_not_kept_alive(
    bridge, hardware_interface
):
    hardware_interface.initialise()
    hardware_interface.command(-0.8, torque_on=True)
    time.sleep(0.3)
    assert hardware_interface.table["heartbeat"] == 0
    assert hardware_interface.table["state_seq"] == 0


def test_the_heartbeat_stops_with_the_controller(linked):
    linked.stop_controller()
    assert wait_until(lambda: linked.table["link_state"] == 0)
    beat = int(linked.table["heartbeat"])
    time.sleep(0.3)
    assert linked.table["heartbeat"] == beat


def test_the_arm_falls_once_its_controller_is_silent(linked, simulation):
    linked.command(-0.8, torque_on=True)
    assert wait_until(lambda: abs(linked.joint_angle() + 0.8) < CLOSE_RAD)
    linked.stop_controller()
    assert wait_until(lambda: simulation.data.joint("Shoulder").qpos[0] > 1.0)


def test_the_bridge_follows_a_restarted_controller_to_its_new_segment(linked):
    linked.restart()
    linked.initialise()
    linked.start_controller()
    assert wait_until(lambda: linked.table["link_state"] == 1)
    linked.command(-0.8, torque_on=True)
    assert wait_until(lambda: abs(linked.joint_angle() + 0.8) < CLOSE_RAD)


def test_stopping_ends_the_bridge_and_reports_the_link_down(linked, bridge, stop):
    stop.set()
    bridge.join(TIMEOUT_S)
    assert not bridge.is_alive()
    assert linked.table["link_state"] == 0


def test_stopping_works_while_no_hardware_interface_answers(bridge, stop):
    stop.set()
    bridge.join(TIMEOUT_S)
    assert not bridge.is_alive()


def test_a_controller_is_silent_after_the_same_delay_as_on_the_hardware():
    (milliseconds,) = re.findall(
        r"CONTROLLER_TIMEOUT: Duration = Duration::from_millis\((\d+)\)",
        HARDWARE_BRIDGE.read_text(encoding="utf-8"),
    )
    assert CONTROLLER_TIMEOUT_S * 1000 == int(milliseconds)

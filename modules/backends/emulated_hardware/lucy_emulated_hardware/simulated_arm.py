# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import logging
import math
import os
from pathlib import Path
import select
import sys
import threading

from lucy_config_generator.actuators import actuator_spec
from lucy_config_generator.data_dir import CONFIG_DIR_ENV
from lucy_config_generator.run_folder import ROBOT_URDF
from lucy_config_generator.stack_command import stack_request
from lucy_emulated_hardware.feetech_servos import FeetechServos
from lucy_emulated_hardware.feetech_servos import from_sign_magnitude
from lucy_emulated_hardware.feetech_servos import sign_magnitude
from lucy_emulated_hardware.hand import Hand
from lucy_emulated_hardware.servo_memory import ServoMemory
from lucy_emulated_hardware.virtual_usb_port import plugged_in
from lucy_mujoco import stack
from lucy_mujoco.bridge import SUPPLY_VOLTS
from lucy_mujoco.bridge import TICK_S
from lucy_mujoco.main import open_simulation
from lucy_mujoco.real_time_pace import RealTimePace
from lucy_mujoco.simulation import Simulation
import numpy as np

USB_FOLDER_ENV = "LUCY_EMULATED_USB"
SERIAL_NUMBER = "SIMULATED-ARM"
ROOM_CELSIUS = 25
TICKS_PER_TURN = 4096
RAD_PER_TICK = 2 * math.pi / TICKS_PER_TURN
JOINT_ZERO_TICKS = TICKS_PER_TURN // 2
MOUNTING_TICKS = 400

MIN_LIMIT = 9
MAX_LIMIT = 11
HOMING_OFFSET = 31
TORQUE_ENABLE = 40
GOAL_POSITION = 42
PRESENT_POSITION = 56
PRESENT_LOAD = 60
PRESENT_VOLTAGE = 62
PRESENT_TEMPERATURE = 63
PRESENT_CURRENT = 69
HOMING_SIGN_BIT = 11
LOAD_SIGN_BIT = 10
CURRENT_SIGN_BIT = 15

log = logging.getLogger(__name__)


class SimulatedArm:

    def __init__(self, simulation: Simulation, memory_file: Path) -> None:
        self._simulation = simulation
        (self._group,) = simulation.groups
        self._current_lsb = np.array(
            [actuator_spec(m)["current_lsb_a"] for m in self._group.actuator_models]
        )
        self._hand = Hand(simulation)
        self._torque_on = np.zeros(len(self._group.joints), dtype=bool)
        self.servos = FeetechServos(len(self._group.joints))
        self._store_calibration()
        self._memory = ServoMemory(memory_file, self.servos)
        self._sense()
        self.servos.set_words(GOAL_POSITION, self.servos.words(PRESENT_POSITION))

    def _store_calibration(self) -> None:
        stops = [
            self._group.servo_angles(limits) / RAD_PER_TICK + JOINT_ZERO_TICKS
            for limits in self._simulation.lower_and_upper_limits(self._group)
        ]
        self.servos.set_words(MIN_LIMIT, np.min(stops, axis=0).astype(int))
        self.servos.set_words(MAX_LIMIT, np.max(stops, axis=0).astype(int))
        self.servos.set_words(HOMING_OFFSET, np.full(len(stops[0]), MOUNTING_TICKS))

    def follow_registers(self, time_s: float) -> None:
        self._memory.save()
        self._obey()
        self._simulation.advance_to(time_s)
        self._sense()

    def _present_ticks(self) -> np.ndarray:
        turned = self._simulation.servo_angles(self._group) / RAD_PER_TICK
        encoders = turned + JOINT_ZERO_TICKS + MOUNTING_TICKS
        homing = from_sign_magnitude(self.servos.words(HOMING_OFFSET), HOMING_SIGN_BIT)
        return (encoders - homing) % TICKS_PER_TURN

    def _obey(self) -> None:
        goals = np.clip(
            self.servos.words(GOAL_POSITION),
            self.servos.words(MIN_LIMIT),
            self.servos.words(MAX_LIMIT),
        )
        errors = (goals - self._present_ticks()) * RAD_PER_TICK
        torque_on = self.servos.memory[:, TORQUE_ENABLE] == 1
        self._simulation.command(
            self._group,
            self._simulation.servo_angles(self._group) + errors,
            torque_on,
        )
        self._hand.hold(torque_on)
        if (torque_on != self._torque_on).any():
            holding = " ".join(str(servo + 1) for servo in np.flatnonzero(torque_on))
            log.info("servos that hold: %s", holding or "none, the arm is limp")
            self._torque_on = torque_on

    def _sense(self) -> None:
        servos = self.servos
        loads = self._simulation.servo_loads(self._group) * 1000
        amps = self._simulation.servo_currents(self._group) / self._current_lsb
        ticks = self._present_ticks().astype(int)
        servos.set_words(PRESENT_POSITION, ticks)
        servos.set_words(PRESENT_LOAD, sign_magnitude(loads.astype(int), LOAD_SIGN_BIT))
        servos.set_words(
            PRESENT_CURRENT, sign_magnitude(amps.astype(int), CURRENT_SIGN_BIT)
        )
        servos.memory[:, PRESENT_VOLTAGE] = int(SUPPLY_VOLTS * 10)
        servos.memory[:, PRESENT_TEMPERATURE] = ROOM_CELSIUS


def run(
    simulation: Simulation, stop: threading.Event, on_tick: Callable[[], None]
) -> None:
    arm = SimulatedArm(simulation, usb_folder() / "servo_memory")
    pace = RealTimePace()
    with plugged_in(usb_folder(), SERIAL_NUMBER) as port:
        log.info("simulated arm plugged in")
        while not stop.is_set():
            if select.select([port], [], [], TICK_S)[0]:
                os.write(port, arm.servos.answer(os.read(port, 4096)))
            arm.follow_registers(pace.due(simulation.time_s))
            on_tick()


def usb_folder() -> Path:
    return Path(os.environ[USB_FOLDER_ENV])


def main() -> None:
    robot_root, headless_marker = (
        Path(argument).resolve() for argument in sys.argv[1:]
    )
    os.environ[CONFIG_DIR_ENV] = str(usb_folder().absolute() / "as_built")
    stack.write_stack(stack_request(robot_root, usb_folder()))
    open_simulation(__name__, str(usb_folder() / ROBOT_URDF), headless_marker.exists())

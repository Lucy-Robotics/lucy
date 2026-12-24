# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Connect a simulated robot to the ros2_control nodes, as the host firmware does a real one."""

from __future__ import annotations

from collections.abc import Callable
import logging
import threading

from lucy_mujoco.real_time_pace import RealTimePace
from lucy_mujoco.servo_group import ServoGroup
from lucy_mujoco.shared_table import SharedTable
from lucy_mujoco.simulation import Simulation

TICK_S = 0.005
ATTACH_RETRY_S = 0.1
# Control is refused to a robot whose servos report no supply.
SUPPLY_VOLTS = 12.0

log = logging.getLogger(__name__)


def run(
    simulation: Simulation, stop: threading.Event, on_tick: Callable[[], None]
) -> None:
    """Simulate in real time until ``stop`` is set, calling ``on_tick`` after each tick."""
    tables: list[tuple[ServoGroup, SharedTable]] = []
    try:
        for group in simulation.groups:
            table = _wait_for_table(group, stop)
            if table is None:
                return
            tables.append((group, table))
        log.info("simulating %s", ", ".join(group.node for group, _ in tables))
        _simulate(simulation, tables, stop, on_tick)
    finally:
        for _, table in tables:
            table.close()


def _wait_for_table(group: ServoGroup, stop: threading.Event) -> SharedTable | None:
    while not stop.is_set():
        table = SharedTable.attach(group.node, len(group.joints))
        if table is not None:
            return table
        stop.wait(ATTACH_RETRY_S)
    return None


def _simulate(
    simulation: Simulation,
    tables: list[tuple[ServoGroup, SharedTable]],
    stop: threading.Event,
    on_tick: Callable[[], None],
) -> None:
    pace = RealTimePace()
    while not stop.wait(TICK_S):
        for group, table in tables:
            command = table.read_command()
            if command is not None:
                simulation.command(group, *command)
        simulation.advance_to(pace.due(simulation.time_s))
        for group, table in tables:
            table.write_state(
                simulation.servo_angles(group),
                simulation.servo_torques(group),
                SUPPLY_VOLTS,
            )
        on_tick()
    log.info(
        "simulated %.1f s at %.2f times real time",
        simulation.time_s,
        pace.real_time_factor(simulation.time_s),
    )

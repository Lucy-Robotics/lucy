# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import logging
import threading

from lucy_mujoco.controller_link import ControllerLink
from lucy_mujoco.real_time_pace import RealTimePace
from lucy_mujoco.servo_group import ServoGroup
from lucy_mujoco.simulation import Simulation

TICK_S = 0.005
SUPPLY_VOLTS = 12.0

log = logging.getLogger(__name__)


def run(
    simulation: Simulation, stop: threading.Event, on_tick: Callable[[], None]
) -> None:
    links = [
        (group, ControllerLink(group.node, len(group.joints)))
        for group in simulation.groups
    ]
    try:
        _wait_for_controllers(links, stop)
        if stop.is_set():
            return
        log.info("simulating %s", ", ".join(group.node for group, _ in links))
        _simulate(simulation, links, stop, on_tick)
    finally:
        for _, link in links:
            link.close()


def _wait_for_controllers(
    links: list[tuple[ServoGroup, ControllerLink]], stop: threading.Event
) -> None:
    waiting = True
    while waiting and not stop.wait(TICK_S):
        tables = [link.follow() for _, link in links]
        waiting = None in tables


def _simulate(
    simulation: Simulation,
    links: list[tuple[ServoGroup, ControllerLink]],
    stop: threading.Event,
    on_tick: Callable[[], None],
) -> None:
    pace = RealTimePace()
    while not stop.wait(TICK_S):
        tables = []
        for group, link in links:
            table = link.follow()
            if table is None:
                simulation.release(group)
            else:
                tables.append((group, table))
        for group, table in tables:
            command = table.read_command()
            if command is not None:
                simulation.command(group, *command)
        simulation.advance_to(pace.due(simulation.time_s))
        for group, table in tables:
            table.write_state(
                positions=simulation.servo_angles(group),
                efforts=simulation.servo_torques(group),
                currents=simulation.servo_currents(group),
                loads=simulation.servo_loads(group),
                volts=SUPPLY_VOLTS,
            )
        on_tick()
    log.info(
        "simulated %.1f s at %.2f times real time",
        simulation.time_s,
        pace.real_time_factor(simulation.time_s),
    )

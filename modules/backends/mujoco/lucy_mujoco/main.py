# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Entry point of the MuJoCo bridge, started by lucy_control_supervisor."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import signal
import sys
import threading

from lucy_mujoco.bridge import run
from lucy_mujoco.robot_description import read_robot_description
from lucy_mujoco.simulation import Simulation


def main() -> None:
    headless = os.environ.get("LUCY_HEADLESS") == "true"
    if sys.platform == "darwin" and not headless:
        _simulate_under_mjpython()
    simulate(headless)


def _simulate_under_mjpython() -> None:
    """Replace this process by MuJoCo's own Python, the only one that opens its window on macOS."""
    mjpython = str(Path(sys.executable).with_name("mjpython"))
    program = "from lucy_mujoco.main import simulate; simulate(headless=False)"
    os.execv(mjpython, [mjpython, "-c", program])


def simulate(headless: bool) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    simulation = Simulation(read_robot_description())
    stop = threading.Event()
    # The supervisor asks with SIGTERM, and on Windows with SIGBREAK.
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    if headless:
        run(simulation, stop, on_tick=lambda: None)
        return

    # Imported here: it loads OpenGL, which a machine without a display may lack.
    from lucy_mujoco.window import Window

    run(simulation, stop, on_tick=Window(simulation).refresh)

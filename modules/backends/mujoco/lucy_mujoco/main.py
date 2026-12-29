# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""``mujoco-bridge <robot.urdf> <file>``: no window while that file exists."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import signal
import sys
import threading

from lucy_mujoco.bridge import run
from lucy_mujoco.simulation import Simulation


def main() -> None:
    urdf, headless_file = sys.argv[1:]
    headless = Path(headless_file).exists() or not _has_screen()
    if sys.platform == "darwin" and not headless:
        _simulate_under_mjpython(urdf)
    simulate(urdf, headless)


def _has_screen() -> bool:
    if not sys.platform.startswith("linux"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _simulate_under_mjpython(urdf: str) -> None:
    mjpython = str(Path(sys.executable).with_name("mjpython"))
    program = (
        "import sys; from lucy_mujoco.main import simulate; "
        "simulate(sys.argv[1], headless=False)"
    )
    os.execv(mjpython, [mjpython, "-c", program, urdf])


def simulate(urdf: str, headless: bool) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    simulation = Simulation(Path(urdf).read_text(encoding="utf-8"))
    if headless:
        run(simulation, stop, on_tick=lambda: None)
        return

    # Imported here: it loads OpenGL, which a machine without a display may lack.
    from lucy_mujoco.window import Window

    run(simulation, stop, on_tick=Window(simulation).refresh)

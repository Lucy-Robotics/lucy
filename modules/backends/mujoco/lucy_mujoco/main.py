# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""``mujoco-bridge <robot.urdf> <file>``: no window while that file exists."""

from __future__ import annotations

from importlib import import_module
import logging
import os
from pathlib import Path
import signal
import sys
import threading

from lucy_mujoco.simulation import Simulation


def main() -> None:
    urdf, headless_file = sys.argv[1:]
    open_simulation("lucy_mujoco.bridge", urdf, Path(headless_file).exists())


def open_simulation(driver: str, urdf: str, headless: bool) -> None:
    headless = headless or not _has_screen()
    if sys.platform == "darwin" and not headless:
        _simulate_under_mjpython(driver, urdf)
    simulate(driver, urdf, headless)


def _has_screen() -> bool:
    if not sys.platform.startswith("linux"):
        return True
    # Imported here: only a window needs it.
    import glfw

    # A set DISPLAY can outlive its session or lack OpenGL, and MuJoCo exits without a window.
    if not glfw.init():
        return False
    glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
    window = glfw.create_window(1, 1, "", None, None)
    glfw.terminate()  # Also drops the hint, which would hide the window of MuJoCo.
    return bool(window)


def _simulate_under_mjpython(driver: str, urdf: str) -> None:
    mjpython = str(Path(sys.executable).with_name("mjpython"))
    program = (
        "import sys; from lucy_mujoco.main import simulate; "
        "simulate(*sys.argv[1:], headless=False)"
    )
    os.execv(mjpython, [mjpython, "-c", program, driver, urdf])


def simulate(driver: str, urdf: str, headless: bool) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    stop = threading.Event()
    for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    run = import_module(driver).run
    simulation = Simulation(Path(urdf).read_text(encoding="utf-8"))
    if headless:
        run(simulation, stop, on_tick=lambda: None)
        return

    # Imported here: it loads OpenGL, which a machine without a display may lack.
    from lucy_mujoco.window import Window

    run(simulation, stop, on_tick=Window(simulation).refresh)

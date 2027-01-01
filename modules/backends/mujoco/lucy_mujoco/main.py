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
from lucy_mujoco.stuck_loop import end_process_when_stuck


def main() -> None:
    urdf, headless_file = sys.argv[1:]
    headless = Path(headless_file).exists() or not _has_screen()
    if sys.platform == "darwin" and not headless:
        _simulate_under_mjpython(urdf)
    simulate(urdf, headless)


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
    loop_turned = threading.Event()
    threading.Thread(
        target=end_process_when_stuck, args=(loop_turned,), daemon=True
    ).start()
    if headless:
        run(simulation, stop, on_tick=loop_turned.set)
        return

    # Imported here: it loads OpenGL, which a machine without a display may lack.
    from lucy_mujoco.window import Window

    window = Window(simulation)

    def on_tick() -> None:
        window.refresh()
        loop_turned.set()

    run(simulation, stop, on_tick=on_tick)

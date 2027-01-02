# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import subprocess
import sys
import threading
import tomllib

from lucy_mujoco.bridge import run
from lucy_mujoco.simulation import Simulation
from one_joint_robot import URDF
import pytest

MODULE = Path(__file__).resolve().parents[1] / "module.toml"
STARTUP_S = 3.0
TIMEOUT_S = 30.0


@pytest.fixture
def ready_command(tmp_path):
    (tmp_path / "robot.urdf").write_text(URDF, encoding="utf-8")
    sim = tomllib.loads(MODULE.read_text(encoding="utf-8"))["units"]["sim@"]
    argv = [
        argument.replace("%t/%i", str(tmp_path)) for argument in sim["ready"]["exec"]
    ]
    assert argv[0] == "python"
    command = subprocess.Popen([sys.executable, *argv[1:]])
    yield command
    command.kill()
    command.wait()


def test_a_heartbeat_left_by_an_earlier_run_is_not_an_answer(
    hardware_interface, ready_command
):
    hardware_interface.initialise()
    hardware_interface.table["heartbeat"] = 5000
    with pytest.raises(subprocess.TimeoutExpired):
        ready_command.wait(STARTUP_S)
    hardware_interface.table["heartbeat"] = 0
    with pytest.raises(subprocess.TimeoutExpired):
        ready_command.wait(STARTUP_S)


def test_the_simulation_is_ready_once_it_answers(hardware_interface, ready_command):
    hardware_interface.initialise()
    with pytest.raises(subprocess.TimeoutExpired):
        ready_command.wait(STARTUP_S)
    hardware_interface.start_controller()
    stop = threading.Event()
    bridge = threading.Thread(
        target=run, args=(Simulation(URDF), stop, lambda: None), daemon=True
    )
    bridge.start()
    assert ready_command.wait(TIMEOUT_S) == 0
    assert hardware_interface.table["link_state"] == 1
    stop.set()
    bridge.join(TIMEOUT_S)

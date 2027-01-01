# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import subprocess
import sys

from one_joint_robot import URDF
import pytest

STUCK_S = 2
TIMEOUT_S = 30.0
STUCK_AFTER_ONE_SECOND = f"""
import sys
from lucy_mujoco import main, stuck_loop

advance_to = main.Simulation.advance_to


def advance_then_hang(simulation, time_s):
    advance_to(simulation, time_s)
    while simulation.time_s > 1.0:
        pass


main.Simulation.advance_to = advance_then_hang
stuck_loop.STUCK_S = {STUCK_S}
main.simulate(sys.argv[1], headless=True)
"""


@pytest.fixture
def simulation(hardware_interface, tmp_path):
    urdf = tmp_path / "robot.urdf"
    urdf.write_text(URDF, encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-c", STUCK_AFTER_ONE_SECOND, str(urdf)],
        stderr=subprocess.PIPE,
        text=True,
    )
    yield process
    process.kill()
    process.communicate()


def test_only_a_loop_that_stops_turning_ends_the_simulation(
    hardware_interface, simulation
):
    with pytest.raises(subprocess.TimeoutExpired):
        simulation.wait(STUCK_S * 3)
    hardware_interface.initialise()
    hardware_interface.start_controller()
    _, log = simulation.communicate(timeout=TIMEOUT_S)
    assert simulation.returncode == 1
    assert "advance_then_hang" in log

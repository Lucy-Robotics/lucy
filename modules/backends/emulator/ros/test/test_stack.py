# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from functools import partial
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from lucy_config_generator.testing.control_backend import calibrate
from lucy_config_generator.testing.control_backend import ControlBackendTests
from lucy_config_generator.testing.control_backend import robot_config
from lucy_config_generator.testing.control_backend import run_stack
from lucy_config_generator.testing.control_backend import write_text
from lucy_emulator import stack

REPOSITORY = Path(__file__).resolve().parents[5]
SO_ARM101 = REPOSITORY / "modules" / "robots" / "so_arm101_urdf"
_config = partial(robot_config, SO_ARM101)
_run = partial(run_stack, stack.main, SO_ARM101)


class TestStack(ControlBackendTests):
    backend = "emulator"
    main = staticmethod(stack.main)
    repository = REPOSITORY
    robot_root = SO_ARM101
    references = Path(__file__).resolve().parent / "references"


def test_calibrated_limits_reach_the_emulator_urdf(tmp_path):
    given = write_text(tmp_path / "given.yaml", _config(calibrate))
    assert _run(tmp_path / "run", "--config", given) == 0
    urdf = ET.parse(tmp_path / "run" / "robot.urdf").getroot()
    limits = [
        (float(param.text), name)
        for interface in urdf.findall("./ros2_control/joint/command_interface")
        for name in ("min", "max")
        for param in interface.findall(f"param[@name='{name}']")
    ]
    assert sorted(limits) == [(-0.1, "min")] * 6 + [(0.1, "max")] * 6


def test_the_emulator_runs_without_the_hardware_module(tmp_path):
    code = (
        "import sys; sys.modules['lucy_hardware'] = None; "
        "from lucy_emulator.stack import main; sys.exit(main(sys.argv[1:]))"
    )
    command = [sys.executable, "-c", code, str(SO_ARM101), str(tmp_path / "run")]
    subprocess.run(command, check=True)
    assert "EmulatorSystem" in (tmp_path / "run" / "robot.urdf").read_text("utf-8")

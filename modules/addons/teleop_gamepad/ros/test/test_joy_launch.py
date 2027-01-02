# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import importlib.util
from pathlib import Path

LAUNCH = Path(__file__).resolve().parents[1] / "launch" / "joy.launch.py"


def test_game_controller_node_reads_the_gamepad_with_the_addon_parameters():
    spec = importlib.util.spec_from_file_location("joy_launch", LAUNCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    (node,) = module.generate_launch_description().entities

    assert (node.node_package, node.node_executable) == ("joy", "game_controller_node")
    assert module.PARAMS.is_file()

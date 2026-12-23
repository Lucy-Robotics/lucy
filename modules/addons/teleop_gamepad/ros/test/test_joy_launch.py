# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import importlib.util
from pathlib import Path
import sys

import pytest
import yaml

LAUNCH = Path(__file__).resolve().parents[1] / "launch" / "joy.launch.py"


@pytest.mark.parametrize(
    "platform, executable, remapped",
    [("linux", "joy_node", False), ("darwin", "game_controller_node", True)],
)
def test_the_gamepad_is_read_in_a_known_button_order(
    monkeypatch, platform, executable, remapped
):
    monkeypatch.setattr(sys, "platform", platform)
    spec = importlib.util.spec_from_file_location("joy_launch", LAUNCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    (node,) = module.generate_launch_description().entities

    assert (node.node_package, node.node_executable) == ("joy", executable)
    assert bool(node._Node__remappings) == remapped
    assert executable in yaml.safe_load(module.PARAMS.read_text(encoding="utf-8"))

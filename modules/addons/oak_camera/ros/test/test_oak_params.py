# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import importlib.util
from pathlib import Path

import pytest

LAUNCH = Path(__file__).resolve().parents[1] / "launch" / "oak.launch.py"


@pytest.fixture
def launch_file(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("oak_launch", LAUNCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module, "get_package_share_directory", lambda package: str(tmp_path / package)
    )
    return module


def test_a_robot_with_its_own_parameters_uses_them(launch_file, tmp_path):
    own = tmp_path / "car" / "config" / "oak.yaml"
    own.parent.mkdir(parents=True)
    own.write_text("")

    assert launch_file.params_file("", "car") == str(own)


def test_a_robot_without_parameters_gets_the_addon_ones(launch_file, tmp_path):
    default = f"{tmp_path / 'lucy_oak_camera'}/config/oak.yaml"

    assert launch_file.params_file("", "arm") == default


def test_given_parameters_win(launch_file):
    assert launch_file.params_file("mine.yaml", "car") == "mine.yaml"

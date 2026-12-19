# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.definition import generation_source
from lucy_config_generator.ensure import ensure_generated
import pytest

ROBOTS = Path(__file__).resolve().parents[3] / "robots"
PACKAGES = sorted(p.parent for p in ROBOTS.glob("*/package.xml"))


def test_the_robot_packages_are_found():
    assert PACKAGES, f"no robot package under {ROBOTS}"


@pytest.mark.parametrize("root", PACKAGES, ids=lambda p: p.name)
def test_a_robot_package_seeds_a_first_start_from_its_definition(root, tmp_path):
    definition = root / "config" / "robot_definition.yaml"
    assert definition.is_file(), (
        f"{root.name} has no config/robot_definition.yaml: its first start on the "
        "emulator stops with 'no active.yaml and no robot definition to seed it from'"
    )
    empty_truth_dir = tmp_path / "hardware"
    empty_truth_dir.mkdir()
    assert generation_source(empty_truth_dir, root, root.name)


@pytest.mark.parametrize("root", PACKAGES, ids=lambda p: p.name)
def test_a_robot_package_generates_the_emulator_files_at_first_start(
    root, tmp_path, monkeypatch
):
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    empty_truth_dir = tmp_path / "hardware"
    empty_truth_dir.mkdir()
    files = ensure_generated(empty_truth_dir, root)
    assert files.ros2_control_xacro.is_file()
    assert files.controllers_yaml.is_file()

# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
import shutil

from lucy_config_generator.actuators import models_without_driver
from lucy_config_generator.definition import generation_source
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.robot_paths import override_file
from lucy_config_generator.robot_variant import write_variant
import pytest
import yaml

ROBOTS = Path(__file__).resolve().parents[3] / "robots"
PACKAGES = sorted(p.parent for p in ROBOTS.glob("*/package.xml"))
DRIVERS = ROBOTS.parent / "backends" / "hardware" / "drivers"


@pytest.fixture
def root(request, tmp_path, monkeypatch):
    if not override_file(request.param).is_file():
        return request.param
    share = tmp_path / "ament" / "share"
    share.mkdir(parents=True)
    for package in PACKAGES:
        shutil.copytree(package, share / package.name)
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "ament"))
    output = tmp_path / "variant" / request.param.name
    write_variant(request.param, output)
    return output


def test_the_robot_packages_are_found():
    assert PACKAGES, f"no robot package under {ROBOTS}"


@pytest.mark.parametrize("root", PACKAGES, ids=lambda p: p.name, indirect=True)
def test_a_robot_package_seeds_a_first_start_from_its_definition(root, tmp_path):
    definition = root / "config" / "robot_definition.yaml"
    assert definition.is_file(), (
        f"{root.name} has no config/robot_definition.yaml: its first start on the "
        "emulator stops with 'no active.yaml and no robot definition to seed it from'"
    )
    empty_truth_dir = tmp_path / "hardware"
    empty_truth_dir.mkdir()
    assert generation_source(empty_truth_dir, root, root.name)


@pytest.mark.parametrize("root", PACKAGES, ids=lambda p: p.name, indirect=True)
def test_a_robot_package_generates_the_emulator_files_at_first_start(
    root, tmp_path, monkeypatch
):
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    empty_truth_dir = tmp_path / "hardware"
    empty_truth_dir.mkdir()
    files = ensure_generated(empty_truth_dir, root)
    assert files.ros2_control_xacro.is_file()
    assert files.controllers_yaml.is_file()


@pytest.mark.parametrize("root", PACKAGES, ids=lambda p: p.name, indirect=True)
def test_a_driver_of_the_repo_describes_every_actuator_of_a_robot(
    root, install_actuators
):
    for path in DRIVERS.glob("*/actuators.yaml"):
        install_actuators(path.parent.name, path.read_text(encoding="utf-8"))
    definition = (root / "config" / "robot_definition.yaml").read_text(encoding="utf-8")
    assert models_without_driver(yaml.safe_load(definition)) == []

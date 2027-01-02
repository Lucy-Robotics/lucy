# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import re

import pytest

CORE = Path(__file__).resolve().parents[2]
PACKAGES = (
    "calibration/lucy_calibration",
    "config_generator/lucy_config_generator",
    "config_pipeline/lucy_config_pipeline",
    "config_store/lucy_config_store",
)
BACKEND_NAMES = (
    "lucy_emulator",
    "lucy_gazebo",
    "lucy_hardware",
    "lucy_ros2_control_hardware",
    "EmulatorSystem",
    "GazeboSimSystem",
    "LucySystemHardware",
)


@pytest.mark.parametrize("package", PACKAGES)
def test_the_core_names_no_backend(package):
    sources = [
        path for path in (CORE / package).rglob("*") if path.suffix in (".py", ".j2")
    ]
    assert sources
    offenders = [
        f"{path.relative_to(CORE)}: {name}"
        for path in sources
        for name in BACKEND_NAMES
        if name in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_only_the_pipeline_names_the_backend_that_owns_the_firmware():
    named = re.compile(r"[\"'](emulator|gazebo|hardware)[\"']")
    config_folder = re.compile(r"/ \"hardware\"|dir\.name == \"hardware\"")
    found = [
        f"{path.relative_to(CORE).as_posix()}: {line}"
        for package in PACKAGES
        for path in (CORE / package).rglob("*.py")
        if "testing" not in path.parts
        for line in path.read_text(encoding="utf-8").splitlines()
        if named.search(config_folder.sub("", line))
    ]
    pipeline = "config_pipeline/lucy_config_pipeline"
    assert sorted(found) == [
        f'{pipeline}/core/pipeline/backend_stack.py: FIRMWARE_BACKEND = "hardware"',
        f'{pipeline}/ros/main.py: FIRMWARES = Path("backends", "hardware", "firmwares")',
    ]

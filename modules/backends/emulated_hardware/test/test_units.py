# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import tomllib

from lucy_emulated_hardware.simulated_arm import USB_FOLDER_ENV
import pytest

MODULES = Path(__file__).resolve().parents[3]


def every_unit() -> dict[str, dict]:
    return {
        f"{manifest.parent.name}.{key}": spec
        for manifest in MODULES.glob("**/module.toml")
        for key, spec in tomllib.loads(manifest.read_text("utf-8"))
        .get("units", {})
        .items()
    }


def started_by(unit: str, robot: str) -> set[str]:
    units, started, pending = every_unit(), set(), [unit]
    while pending:
        key = pending.pop().removeprefix("?").removesuffix("%i").replace("%1", robot)
        if key in units and key not in started:
            started.add(key)
            pending += units[key].get("requires", []) + units[key].get("wants", [])
    return started


def test_only_this_backend_replaces_the_usb_ports():
    replacing = {
        key
        for key, spec in every_unit().items()
        if USB_FOLDER_ENV in spec.get("env", {})
    }
    assert replacing == {"emulated_hardware.robot@"}


@pytest.mark.parametrize("robot", ["so_arm101_urdf", "inmoov_urdf"])
def test_the_real_robot_never_starts_the_emulated_servos(robot):
    for unit in ("lucy.hardware@", f"{robot}.robot@"):
        emulated = {key for key in started_by(unit, robot) if "emulated" in key}
        assert not emulated


def test_it_starts_every_unit_of_the_real_robot():
    real = started_by("lucy.hardware@", "so_arm101_urdf") - {"lucy.hardware@"}
    assert real <= started_by("lucy.emulated_hardware@", "so_arm101_urdf")


def test_only_robots_with_servos_to_calibrate_are_accepted():
    (robot,) = every_unit()["lucy.emulated_hardware@"]["args"]
    accepted = [
        root.name
        for root in (MODULES / "robots").iterdir()
        if all((root / file).is_file() for file in robot["module_files"])
    ]
    assert accepted == ["so_arm101_urdf"]

# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""
Exit 0 only when every enabled actuator of the active hardware config is calibrated.

A lucyd oneshot (``hardware.calibrated@``): ``ros2_control`` requires it, so the
controller manager stays off until the calibration wizard has written the physical
limits. A failure here is the expected "waiting for calibration" state, not an error.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

import yaml

from .data_dir import resolve_config_dir
from .generated_files import generated_files
from .uncalibrated import missing_physical_limits

UNREADABLE_CONFIG = "(hardware config unreadable)"


def uncalibrated_actuators(hardware_yaml: Path) -> list[str]:
    """List the actuators without physical limits (the whole config if unreadable)."""
    try:
        data = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return [UNREADABLE_CONFIG]
    if not isinstance(data, dict):
        return [UNREADABLE_CONFIG]
    return missing_physical_limits(data)


def hardware_yaml_of(robot_package: str) -> Path:
    """Return the generated source of the active preset, else the active preset itself."""
    config_dir = resolve_config_dir(robot_package)
    source = generated_files(config_dir).source_yaml
    return (
        source
        if source is not None and source.is_file()
        else config_dir / "active.yaml"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail while an enabled actuator has no physical limits."
    )
    parser.add_argument("robot_root", type=Path)
    args = parser.parse_args(argv)
    missing = uncalibrated_actuators(hardware_yaml_of(args.robot_root.resolve().name))
    if not missing:
        return 0
    print(
        "calibration requise: no physical limits for "
        + ", ".join(missing)
        + "; ros2_control stays off until a calibrated preset is activated",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())

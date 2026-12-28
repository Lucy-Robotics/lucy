# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Gate of ``hardware.calibrated@``: no ros2_control on an uncalibrated robot."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from lucy_config_generator.publish import SOURCE_FILE
from lucy_config_generator.uncalibrated import missing_physical_limits
import yaml

UNREADABLE_CONFIG = "(hardware config unreadable)"


def uncalibrated_actuators(hardware_yaml: Path) -> list[str]:
    """List the actuators without physical limits (the whole config if unreadable)."""
    try:
        data = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        return [UNREADABLE_CONFIG]
    if not isinstance(data, dict):
        return [UNREADABLE_CONFIG]
    return missing_physical_limits(data)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fail while an enabled actuator has no physical limits."
    )
    parser.add_argument("run_dir", type=Path, help="Run folder of the instance.")
    args = parser.parse_args(argv)
    hardware_yaml = args.run_dir / SOURCE_FILE
    if not hardware_yaml.is_file():
        print(
            f"{hardware_yaml} is missing: hardware.urdf@ writes it, "
            "restart the hardware stack; ros2_control stays off",
            file=sys.stderr,
        )
        return 1
    missing = uncalibrated_actuators(hardware_yaml)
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

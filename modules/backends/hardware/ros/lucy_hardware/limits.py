# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import re

from lucy_config_generator.errors import CalibrationError
from lucy_config_generator.limits import urdf_limits_from_config
from lucy_config_generator.physical_limits import has_physical_limits
from lucy_config_generator.publish import PublishedFiles
from lucy_config_generator.publish import require_unchanged
import yaml

# Generated values are written with six significant digits.
LIMIT_TOLERANCE_RAD = 1e-3


def generated_limit_mismatches(xacro_text: str, config: dict) -> list[str]:
    """Describe where a generated ros2_control xacro disagrees with this config."""
    problems: list[str] = []
    for actuator in config.get("actuators") or []:
        joint = str(actuator.get("urdf_joint") or "").strip()
        if not joint or not has_physical_limits(actuator):
            continue
        section = re.search(
            rf'<joint name="{re.escape(joint)}">(.*?)</joint>', xacro_text, re.S
        )
        if section is None:
            problems.append(f"{joint}: not in the generated xacro")
            continue
        lower, upper = urdf_limits_from_config({"actuators": [actuator]})[joint]
        expected = {
            "offset": float(actuator["offset"]),
            "limit_min": float(actuator["limit_min"]),
            "limit_max": float(actuator["limit_max"]),
            "min": lower,
            "max": upper,
        }
        for name, wanted in expected.items():
            found = re.search(
                rf'<param name="{name}">([^<]+)</param>', section.group(1)
            )
            if found is None:
                problems.append(f"{joint}: no {name} param")
            elif abs(float(found.group(1)) - wanted) > LIMIT_TOLERANCE_RAD:
                problems.append(
                    f"{joint}: {name} is {found.group(1)}, expected {wanted:g}"
                )
    return problems


def require_calibrated_limits(
    source_text: str, generated: PublishedFiles, ros2_control_xacro: str
) -> None:
    config = yaml.safe_load(source_text)
    if generated.joint_limits is None or "calibration" not in config:
        return
    xacro_text = (generated.folder / ros2_control_xacro).read_text(encoding="utf-8")
    problems = generated_limit_mismatches(xacro_text, config)
    if problems:
        require_unchanged(generated)
        raise CalibrationError(
            "generated limits do not match the calibration:\n  " + "\n  ".join(problems)
        )

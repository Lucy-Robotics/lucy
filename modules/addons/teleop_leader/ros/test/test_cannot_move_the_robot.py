# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "lucy_teleop"


def test_the_node_has_no_way_to_command_the_robot():
    source = "\n".join(p.read_text(encoding="utf-8") for p in PACKAGE.glob("*.py"))
    for forbidden in (
        "ClientControl",
        "/lucy/control",
        "JointTrajectory",
        "joint_trajectory",
    ):
        assert forbidden not in source, forbidden

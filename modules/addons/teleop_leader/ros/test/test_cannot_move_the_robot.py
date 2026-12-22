# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "lucy_teleop"


def test_the_node_has_no_way_to_command_the_robot():
    source = "\n".join(p.read_text(encoding="utf-8") for p in PACKAGE.glob("*.py"))
    for forbidden in (
        "ClientControl",
        "/lucy/control",
        "joint_trajectory",
        "ros2_control",
    ):
        assert forbidden not in source, forbidden


def test_the_only_trajectory_the_node_publishes_goes_to_lucy_api():
    source = (PACKAGE / "leader_node.py").read_text(encoding="utf-8")
    assert 'TARGETS_TOPIC = "/lucy/teleop_leader/targets"' in source
    assert source.count("create_publisher(JointTrajectory") == 1
    assert "create_publisher(JointTrajectory, TARGETS_TOPIC" in source

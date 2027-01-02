# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop import leader_node


def test_a_robot_without_leader_profile_exits_cleanly(monkeypatch, tmp_path):
    monkeypatch.setenv("LUCY_ROBOT_PACKAGE", "other_robot")
    monkeypatch.setattr(
        leader_node, "get_package_share_directory", lambda _robot: str(tmp_path)
    )

    assert leader_node.main() is None

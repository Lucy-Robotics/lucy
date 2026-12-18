# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json

from lucy_teleop.follower_guard import open_follower_serial
from lucy_teleop.follower_guard import SettledLeader


def status(*arms):
    return json.dumps({"arms": [{"serial": s, "open": o} for s, o in arms]})


def test_the_arm_the_firmware_opened_is_the_follower():
    assert open_follower_serial(status(("L1", False), ("NEW", True))) == "NEW"


def test_no_open_arm_or_a_broken_status_names_no_follower():
    assert open_follower_serial(status(("L1", False))) == ""
    assert open_follower_serial("not json") == ""
    assert open_follower_serial("[]") == ""


def test_a_new_arm_is_a_leader_only_once_it_stayed_unclaimed():
    settle = SettledLeader(settle_s=3.0)
    assert settle.update("/dev/a", 0.0) is None
    assert settle.update("/dev/a", 2.9) is None
    assert settle.update("/dev/a", 3.0) == "/dev/a"


def test_the_wait_starts_over_when_the_candidate_changes_or_goes():
    settle = SettledLeader(settle_s=3.0)
    settle.update("/dev/a", 0.0)
    assert settle.update(None, 2.0) is None
    assert settle.update("/dev/a", 2.5) is None
    assert settle.update("/dev/a", 5.5) == "/dev/a"
    assert settle.update("/dev/b", 6.0) is None

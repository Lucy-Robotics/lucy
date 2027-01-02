# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json

from lucy_teleop.follower_guard import firmware_arms
from lucy_teleop.follower_guard import SettledLeader


def status(*arms, selected=None):
    return json.dumps(
        {"arms": [{"serial": s, "open": o} for s, o in arms], "selected": selected}
    )


def test_the_firmware_holds_the_arm_it_opened_and_the_one_it_was_asked_for():
    assert firmware_arms(status(("L1", False), ("NEW", True))) == ("NEW", {"NEW"})
    assert firmware_arms(status(("L1", False), selected="L1")) == ("", {"L1"})


def test_no_open_arm_or_a_broken_status_holds_nothing():
    assert firmware_arms(status(("L1", False))) == ("", set())
    assert firmware_arms("not json") == ("", set())
    assert firmware_arms("[]") == ("", set())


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

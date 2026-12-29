# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop.soft_start import FOLLOW_STEP_MS
from lucy_teleop.soft_start import pose_gap
from lucy_teleop.soft_start import soft_start_step_ms
from lucy_teleop.soft_start import SoftStart
import pytest


def test_the_gap_is_the_largest_joint_error_ignoring_joints_without_feedback():
    assert pose_gap({"a": 1, "b": -1, "c": 3}, {"a": 0.5, "b": 0}) == 1


def test_the_soft_start_is_slow_its_cap_rises_from_3_s_and_goes_at_5_s():
    assert soft_start_step_ms(1000, 1) == 2000
    assert soft_start_step_ms(4000, 1) == pytest.approx(1000 / 5.25)
    assert soft_start_step_ms(5000, 1) == FOLLOW_STEP_MS


def test_once_the_follower_is_on_the_leader_it_follows_normally_at_once():
    assert soft_start_step_ms(500, 0.01) == FOLLOW_STEP_MS


def test_nothing_is_sent_before_the_soft_start_begins():
    assert SoftStart().step_ms({"a": 0.0}, {"a": 0.0}, 0.0) is None


def test_nothing_is_sent_while_a_joint_has_no_measured_position():
    start = SoftStart()
    start.restart(0.0)
    assert start.step_ms({"a": 1.0, "b": 0.0}, {"a": 0.0}, 0.1) is None
    assert start.step_ms({"a": 1.0, "b": 0.0}, {"a": 0.0, "b": 0.0}, 1.0) == 2000


def test_the_follower_keeps_the_normal_step_once_it_reached_the_leader():
    start = SoftStart()
    start.restart(0.0)
    assert start.step_ms({"a": 0.0}, {"a": 0.0}, 0.1) == FOLLOW_STEP_MS
    assert start.step_ms({"a": 2.0}, {}, 0.2) == FOLLOW_STEP_MS


def test_a_restart_slows_the_follower_down_again():
    start = SoftStart()
    start.restart(0.0)
    start.step_ms({"a": 0.0}, {"a": 0.0}, 0.1)
    start.restart(10.0)
    assert start.step_ms({"a": 1.0}, {"a": 0.0}, 11.0) == 2000

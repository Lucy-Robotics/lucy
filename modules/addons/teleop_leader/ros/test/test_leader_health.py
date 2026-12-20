# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json
from types import SimpleNamespace

from builtin_interfaces.msg import Time
from lucy_teleop import leader_node
from lucy_teleop.leader_arm import LeaderArm
from lucy_teleop.leader_arm import REG_HOMING_OFFSET
from lucy_teleop.leader_arm import REG_MAX_LIMIT
from lucy_teleop.leader_arm import REG_MIN_LIMIT
from lucy_teleop.leader_arm import REG_PRESENT_POSITION
from lucy_teleop.leader_arm import ticks_to_joint
from lucy_teleop.leader_health import LeaderHealth
from lucy_teleop.soft_start import FOLLOW_STEP_MS
from lucy_teleop.soft_start import SoftStart
import pytest
from sensor_msgs.msg import JointState

NAMES = ["Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw"]
MIN_SPANS = [1700, 1700, 1550, 1650, 500, 1050]
PROFILE = {
    i: {"id": i, "name": name, "min_span": span, "full_turn": name == "Wrist_Roll"}
    for i, (name, span) in enumerate(zip(NAMES, MIN_SPANS), start=1)
}
HEALTHY = {
    1: (1222, 796, 3310),
    2: (-1806, 797, 3270),
    3: (-1383, 867, 3071),
    4: (-1484, 912, 3232),
    5: (366, 0, 4095),
    6: (975, 2046, 3206),
}
REST = dict.fromkeys(HEALTHY, 2048)
JAW, ROLL = 6, 5


class FakeArm(LeaderArm):
    def __init__(self, calibration=HEALTHY, ticks=REST, dropped=()):
        self._ids = list(PROFILE)
        self.ticks = dict(ticks)
        self.dropped = list(dropped)
        self.closed = False
        columns = list(zip(*calibration.values()))
        self.stored = {
            register: dict(zip(calibration, column))
            for register, column in zip(
                (REG_HOMING_OFFSET, REG_MIN_LIMIT, REG_MAX_LIMIT), columns
            )
        }

    def _read(self, register):
        if register == REG_PRESENT_POSITION:
            return dict(self.ticks)
        values = dict(self.stored[register])
        if register in self.dropped:
            self.dropped.remove(register)
            values.pop(JAW)
        return values

    def close(self):
        self.closed = True


def with_servo(servo_id, offset, low, high):
    return {**HEALTHY, servo_id: (offset, low, high)}


def without_jaw(values):
    return {i: v for i, v in values.items() if i != JAW}


@pytest.fixture
def start(monkeypatch, tmp_path):
    monkeypatch.setattr(leader_node.list_ports, "comports", lambda: [])

    def make(arm):
        monkeypatch.setattr(leader_node, "LeaderArm", lambda *_: arm)
        node = leader_node.LeaderTeleop.__new__(leader_node.LeaderTeleop)
        published = SimpleNamespace(status=[], poses=[], targets=[])
        node.__dict__.update(
            _joints=dict(enumerate(NAMES, start=1)),
            _health=LeaderHealth(PROFILE),
            _gripper={JAW},
            _bindings=tmp_path / "bindings.yaml",
            _store=SimpleNamespace(
                lerobot_json_path=lambda _: tmp_path / "follower.json",
                read_active_yaml=lambda: "",
            ),
            _enabled=True,
            _following=False,
            _available=True,
            _arm=None,
            _missed=0,
            _message="",
            _problem=False,
            _soft_start=SoftStart(),
            _measured=dict.fromkeys(NAMES, 0.0),
            _leader=lambda *_: ("/dev/leader", ""),
            _status=SimpleNamespace(
                publish=lambda m: published.status.append(json.loads(m.data))
            ),
            _pose=SimpleNamespace(publish=published.poses.append),
            _targets=SimpleNamespace(publish=published.targets.append),
            get_logger=lambda: SimpleNamespace(info=lambda _: None),
            get_clock=lambda: SimpleNamespace(now=lambda: SimpleNamespace(to_msg=Time)),
        )
        node._detect()
        return node, published

    return make


def follow(node, data=True):
    return node._on_follow(SimpleNamespace(data=data), SimpleNamespace())


def assert_refused(node, published, *words):
    last = published.status[-1]
    assert last["problem"] and not last["reading"] and not last["following"]
    for word in words:
        assert word in last["message"]
    assert node._arm is None
    assert not follow(node).success


@pytest.mark.parametrize(
    "calibration",
    [
        HEALTHY,
        with_servo(3, 0, 867, 3071),
        with_servo(ROLL, -2, 1841, 3461),
    ],
    ids=["usual", "homed exactly at mid turn", "partial wrist roll"],
)
def test_a_healthy_leader_is_followed(start, calibration):
    node, published = start(FakeArm(calibration))
    follow(node)
    node._step()
    assert published.status[-1]["calibrated"] and not published.status[-1]["problem"]
    assert len(published.poses) == len(published.targets) == 1


def test_each_joint_is_mapped_on_the_range_of_the_follower(start, tmp_path):
    follower = {**{i: (700, 3300) for i in PROFILE}, JAW: (1982, 3482)}
    (tmp_path / "bindings.yaml").write_text("selected_adapter: F1", encoding="utf-8")
    (tmp_path / "follower.json").write_text(
        json.dumps(
            {
                str(i): {"id": i, "range_min": low, "range_max": high}
                for i, (low, high) in follower.items()
            }
        ),
        encoding="utf-8",
    )
    node, published = start(FakeArm(ticks={**REST, JAW: 1990}))
    node._step()
    assert "tick to tick" not in published.status[-1]["message"]
    pose = dict(zip(published.poses[0].name, published.poses[0].position))
    assert pose["Jaw"] == pytest.approx(-0.1012, abs=1e-4)
    assert pose["Rotation"] == pytest.approx(ticks_to_joint(2048 - 2053 + 2000))


def test_a_joint_that_does_not_move_is_not_a_fault(start):
    node, published = start(FakeArm())
    follow(node)
    for _ in range(leader_node.MAX_MISSED_READS * 3):
        node._step()
    assert published.status[-1]["following"]


@pytest.mark.parametrize(
    "servo_id, stored",
    [
        (JAW, (0, 0, 4095)),
        (JAW, (975, 0, 4095)),
        (JAW, (975, 3206, 2046)),
        (JAW, (975, 2046, 2100)),
        (3, (-1383, 0, 0)),
        (ROLL, (0, 0, 4095)),
        (ROLL, (366, 0, 0)),
        (ROLL, (366, 0, 65535)),
    ],
)
def test_a_bad_stored_calibration_is_refused(start, servo_id, stored):
    arm = FakeArm(with_servo(servo_id, *stored))
    node, published = start(arm)
    assert_refused(node, published, PROFILE[servo_id]["name"], "Calibrate the leader")
    assert published.status[-1]["calibrated"] is False
    assert arm.closed
    for name in set(NAMES) - {PROFILE[servo_id]["name"]}:
        assert name not in published.status[-1]["message"]


def test_a_calibration_that_cannot_be_read_is_refused(start):
    node, published = start(FakeArm(dropped=[REG_MIN_LIMIT] * 3))
    assert_refused(node, published, "cannot read the calibration", "Jaw")


def test_one_lost_reply_does_not_refuse_the_leader(start):
    _, published = start(FakeArm(dropped=[REG_MIN_LIMIT, REG_HOMING_OFFSET]))
    assert published.status[-1]["reading"]


def test_a_servo_that_does_not_answer_is_named(start):
    node, published = start(FakeArm(ticks=without_jaw(REST)))
    assert_refused(node, published, "cannot read the leader arm's Jaw")


def test_a_servo_lost_while_following_stops_the_follower_and_is_named(start):
    arm = FakeArm()
    node, published = start(arm)
    follow(node)
    arm.ticks = without_jaw(REST)
    for _ in range(leader_node.MAX_MISSED_READS):
        node._step()
    assert not published.targets
    assert_refused(node, published, "cannot read the leader arm's Jaw")


@pytest.mark.parametrize("ticks", [3, 1740, 3510])
def test_a_position_far_outside_its_range_is_never_sent(start, ticks):
    arm = FakeArm()
    node, published = start(arm)
    follow(node)
    arm.ticks[JAW] = ticks
    node._step()
    assert not published.poses and not published.targets
    assert_refused(node, published, "Jaw", str(ticks), "Calibrate the leader")


def test_a_position_just_outside_its_range_is_followed(start):
    arm = FakeArm(ticks={**REST, JAW: 1990, ROLL: 4095})
    node, published = start(arm)
    follow(node)
    node._step()
    assert published.targets


def test_the_problem_stays_shown_when_the_panel_ends_the_delegation(start):
    arm = FakeArm()
    node, published = start(arm)
    follow(node)
    arm.ticks[JAW] = 3
    node._step()
    follow(node, data=False)
    assert_refused(node, published, "Jaw")


def test_the_follower_catches_up_gently_after_a_gap_in_the_reads(start):
    arm = FakeArm()
    node, published = start(arm)
    follow(node)
    node._step()
    assert (
        published.targets[-1].points[0].time_from_start.nanosec
        == FOLLOW_STEP_MS * 1_000_000
    )
    arm.ticks = without_jaw(REST)
    for _ in range(leader_node.MAX_MISSED_READS - 1):
        node._step()
    arm.ticks = {**REST, 1: 2048 + 652}
    node._step()
    assert published.targets[-1].points[0].time_from_start.sec >= 1


def test_a_controller_message_does_not_wait_for_the_leader(start):
    node, published = start(FakeArm())
    node._on_measured(JointState(name=NAMES, position=[0.0] * len(NAMES)))
    assert not published.poses
    assert set(node._measured) == set(NAMES)


def test_the_leader_is_read_more_often_while_the_control_is_fast(start):
    node, _ = start(FakeArm())
    node._read_timer = SimpleNamespace()
    for state, rate in (({"fast": True}, 500), ({"fast": False}, 120), ({}, 120)):
        node._on_control_state(SimpleNamespace(data=json.dumps(state)))
        assert node._read_timer.timer_period_ns == 1_000_000_000 // rate

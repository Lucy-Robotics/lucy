# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import math
import sys
from types import SimpleNamespace

from lucy_teleop import leader_arm
from lucy_teleop.leader_arm import actuator_mappings
from lucy_teleop.leader_arm import find_leader
from lucy_teleop.leader_arm import follower_serials
from lucy_teleop.leader_arm import follower_ticks_to_joint
from lucy_teleop.leader_arm import LeaderArm
from lucy_teleop.leader_arm import ticks_to_joint
from lucy_teleop.leader_arm import to_follower_ticks
import pytest


def port(serial_number, device="/dev/ttyACM0", vid=0x1A86, pid=0x55D3):
    return SimpleNamespace(vid=vid, pid=pid, serial_number=serial_number, device=device)


def test_calibration_pose_is_urdf_zero():
    assert ticks_to_joint(2048) == 0.0
    assert math.isclose(ticks_to_joint(3072), math.pi / 2)


def test_follower_serials_come_from_the_bindings():
    bindings = {
        "selected_adapter": "F1",
        "adapters": {"F2": {"config_name": "so101_F2"}},
    }
    assert follower_serials(bindings) == {"F1", "F2"}
    assert follower_serials({**bindings, "leader_adapter": "F2"}) == {"F1"}
    assert follower_serials({}) == set()


def test_find_leader_takes_the_one_arm_that_is_not_the_follower():
    ports = [
        port("F1", "/dev/a"),
        port("L1", "/dev/b"),
        port("X", "/dev/c", vid=0x2341),
    ]
    assert find_leader(ports, {"F1"}, open_serial="F1") == ("/dev/b", "")


def test_find_leader_refuses_to_guess():
    arms = [port("F1", "/dev/f"), port("A", "/dev/a"), port("B", "/dev/b")]
    device, why = find_leader(arms, set(), open_serial="F1")
    assert device is None and "2 SO-101 arms" in why
    device, why = find_leader([port("F1")], {"F1"}, open_serial="F1")
    assert device is None and "only the follower" in why
    assert find_leader([], set())[0] is None


def test_an_arm_is_never_taken_for_the_leader_while_no_follower_is_open():
    device, why = find_leader([port("NEW", "/dev/n")], set(), held={"GONE"})
    assert device is None and "no follower arm is open" in why


def test_the_assigned_leader_is_the_leader_unless_the_firmware_holds_it():
    arms = [port("F1", "/dev/f"), port("L1", "/dev/l")]
    assert find_leader(arms, {"F1"}, assigned="L1") == ("/dev/l", "")
    device, why = find_leader(arms, {"F1"}, assigned="L1", held={"L1"})
    assert device is None and "being calibrated" in why
    device, why = find_leader([port("F1")], {"F1"}, assigned="L1")
    assert device is None and "L1" in why


def test_body_joints_meet_at_the_middle_of_each_arms_range():
    assert to_follower_ticks(2020, (700, 3340), (782, 3422), gripper=False) == 2102
    assert to_follower_ticks(2120, (700, 3340), (782, 3422), gripper=False) == 2202


def test_the_gripper_maps_by_share_of_each_range():
    leader, follower = (2040, 3258), (1982, 3482)
    assert to_follower_ticks(2040, leader, follower, gripper=True) == 1982
    assert to_follower_ticks(3258, leader, follower, gripper=True) == 3482
    assert to_follower_ticks(2649, leader, follower, gripper=True) == pytest.approx(
        2731, abs=1
    )
    assert to_follower_ticks(4000, leader, follower, gripper=True) == 3482


@pytest.fixture
def firmware(monkeypatch, tmp_path):
    """Make the leader read from a script in place of the firmware."""

    def make(script):
        path = tmp_path / "firmware.py"
        path.write_text(script, encoding="utf-8")
        popen = leader_arm.subprocess.Popen
        monkeypatch.setattr(leader_arm, "bridge_executable", lambda _: str(path))
        monkeypatch.setattr(
            leader_arm.subprocess,
            "Popen",
            lambda args, **kwargs: popen([sys.executable, *args], **kwargs),
        )
        return LeaderArm("L1")

    return make


def test_the_leader_is_read_by_the_firmware_of_the_follower(firmware):
    arm = firmware(
        "import sys\n"
        "assert sys.argv[1:] == ['--leader', 'L1']\n"
        "answers = {'ticks': '{\"1\":2048}', 'calibration': '{\"1\":[-3,700,3340]}'}\n"
        "for line in sys.stdin:\n"
        "    print(answers[line.strip()], flush=True)\n"
    )
    assert arm.read_ticks() == {1: 2048}
    assert arm.calibration() == {1: (-3, 700, 3340)}
    arm.close()


def test_a_leader_whose_firmware_stopped_is_an_os_error_not_a_crash(firmware):
    arm = firmware("")
    with pytest.raises(OSError):
        arm.read_ticks()
    with pytest.raises(OSError):
        arm.read_ticks()
    arm.close()


def test_the_follower_offset_trim_moves_the_joint_zero():
    trimmed = actuator_mappings(
        {
            "actuators": [
                {"physical_pin": 6, "offset": 3.344, "direction": 1, "scale": 1}
            ]
        }
    )[6]
    closed = 2048 * 3.344 / math.pi  # the follower servo where the trimmed jaw reads 0
    assert math.isclose(follower_ticks_to_joint(closed, trimmed), 0.0, abs_tol=1e-9)
    assert follower_ticks_to_joint(2048, None) == 0.0

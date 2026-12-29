# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import control_rate
import pytest

CONTROLLERS = """controller_manager:
  ros__parameters:
    update_rate: 100
    arm_controller:
      type: joint_trajectory_controller/JointTrajectoryController
"""


@pytest.fixture
def robot(tmp_path):
    (tmp_path / "robot" / "config").mkdir(parents=True)
    return tmp_path / "robot"


def test_the_robot_names_its_normal_rate_or_has_a_single_one(robot):
    assert control_rate.normal_rate_hz(robot) is None
    (robot / "config" / "control.launch.yaml").write_text("normal_rate_hz: 60\n")
    assert control_rate.normal_rate_hz(robot) == 60


def test_fast_is_kept_in_the_run_folder(tmp_path):
    assert not control_rate.is_fast(tmp_path)
    control_rate.set_fast(tmp_path, True)
    assert control_rate.is_fast(tmp_path)
    control_rate.set_fast(tmp_path, False)
    control_rate.set_fast(tmp_path, False)
    assert not control_rate.is_fast(tmp_path)


def test_only_the_rate_changes_in_the_controllers(tmp_path):
    source, target = tmp_path / "source.yaml", tmp_path / "controllers.yaml"
    source.write_text(CONTROLLERS)
    control_rate.write_controllers(source, target, None)
    assert target.read_text() == CONTROLLERS
    control_rate.write_controllers(source, target, 60)
    assert target.read_text() == CONTROLLERS.replace("100", "60")
    assert control_rate.read_rate_hz(target) == 60


def test_the_so_arm101_turns_at_60_hz_until_fast():
    robots = Path(__file__).resolve().parents[3] / "robots"
    assert control_rate.normal_rate_hz(robots / "so_arm101_urdf") == 60

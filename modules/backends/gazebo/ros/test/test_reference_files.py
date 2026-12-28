# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator.stack_command import stack_request
from lucy_config_generator.testing.reference_files import check_reference
from lucy_config_generator.testing.reference_files import run_folder_summary
from lucy_config_generator.testing.user_folders import folder_tokens
from lucy_gazebo import stack
from lucy_gazebo.robot import RobotNotSimulated
import pytest

REPOSITORY = Path(__file__).resolve().parents[5]
ROBOTS = sorted(
    manifest.parent for manifest in REPOSITORY.glob("modules/robots/*/package.xml")
)
REFERENCES = Path(__file__).resolve().parent / "references"


def test_robots_of_the_repo_are_found():
    assert ROBOTS


@pytest.mark.parametrize("robot_root", ROBOTS, ids=lambda path: path.name)
def test_generated_files_match_the_reference(robot_root, tmp_path):
    run_dir = tmp_path / "run"
    try:
        stack.write_stack(stack_request(robot_root, run_dir))
    except RobotNotSimulated as error:
        assert not any(tmp_path.iterdir())
        summary = f"refused: {error}\n"
    else:
        tokens = folder_tokens(tmp_path, run_dir, REPOSITORY)
        summary = run_folder_summary(run_dir, tokens)
    check_reference(summary, REFERENCES / f"{robot_root.name}.gazebo.txt")


def test_every_reference_belongs_to_a_robot():
    expected = {f"{robot.name}.gazebo.txt" for robot in ROBOTS}
    assert {path.name for path in REFERENCES.iterdir()} == expected

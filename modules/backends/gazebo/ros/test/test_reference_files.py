# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import actuators
from lucy_config_generator.testing.reference_files import check_reference
from lucy_config_generator.testing.reference_files import run_folder_summary
from lucy_gazebo import stack
from lucy_gazebo.robot import RobotNotSimulated
import pytest

REPOSITORY = Path(__file__).resolve().parents[5]
ROBOTS = sorted(
    manifest.parent for manifest in REPOSITORY.glob("modules/robots/*/package.xml")
)
REFERENCES = Path(__file__).resolve().parent / "references"


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "no_overlay"))
    monkeypatch.setattr(stack, "ensure_sim_meshes", lambda *_args: None)
    actuators.catalogue.cache_clear()
    yield
    actuators.catalogue.cache_clear()


def test_robots_of_the_repo_are_found():
    assert ROBOTS


@pytest.mark.parametrize("robot_root", ROBOTS, ids=lambda path: path.name)
def test_generated_files_match_the_reference(robot_root, tmp_path):
    run_dir = tmp_path / "run"
    try:
        stack.write_stack(robot_root, run_dir)
    except RobotNotSimulated as error:
        assert not any(tmp_path.iterdir())
        summary = f"refused: {error}\n"
    else:
        tokens = {
            run_dir: "<run>",
            tmp_path / "cache": "<cache>",
            tmp_path / "data": "<data>",
            REPOSITORY: "<repo>",
        }
        summary = run_folder_summary(run_dir, tokens)
    check_reference(summary, REFERENCES / f"{robot_root.name}.gazebo.txt")


def test_every_reference_belongs_to_a_robot():
    expected = {f"{robot.name}.gazebo.txt" for robot in ROBOTS}
    assert {path.name for path in REFERENCES.iterdir()} == expected

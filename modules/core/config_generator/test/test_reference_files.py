# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_config_generator import actuators
from lucy_config_generator import backend_stack
from lucy_config_generator.testing.reference_files import check_reference
from lucy_config_generator.testing.reference_files import run_folder_summary
from lucy_config_generator.testing.reference_files import UPDATE_ENV
import pytest

REPOSITORY = Path(__file__).resolve().parents[4]
ROBOTS = sorted(
    manifest.parent for manifest in REPOSITORY.glob("modules/robots/*/package.xml")
)
REFERENCES = Path(__file__).resolve().parent / "references"

URDF = """<robot name="arm">
  <ros2_control name="arm_system" type="system">
    <hardware><plugin>some/Plugin</plugin></hardware>
    <joint name="first"><command_interface name="position"/></joint>
    <joint name="second"><command_interface name="position"/></joint>
  </ros2_control>
  <joint name="first" type="revolute"><limit lower="-1.0" upper="1.0"/></joint>
</robot>
"""


@pytest.fixture(autouse=True)
def user_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(tmp_path / "no_overlay"))
    actuators.catalogue.cache_clear()
    yield
    actuators.catalogue.cache_clear()


def tokens(tmp_path, run_dir):
    return {
        run_dir: "<run>",
        tmp_path / "cache": "<cache>",
        tmp_path / "data": "<data>",
        REPOSITORY: "<repo>",
    }


def test_robots_of_the_repo_are_found():
    assert ROBOTS


@pytest.mark.parametrize("backend", backend_stack.BACKENDS)
@pytest.mark.parametrize("robot_root", ROBOTS, ids=lambda path: path.name)
def test_generated_files_match_the_reference(robot_root, backend, tmp_path):
    run_dir = tmp_path / "run"
    backend_stack.write_backend_stack(robot_root, backend, run_dir)
    check_reference(
        run_folder_summary(run_dir, tokens(tmp_path, run_dir)),
        REFERENCES / f"{robot_root.name}.{backend}.txt",
    )


def test_every_reference_belongs_to_a_robot_and_a_backend():
    expected = {
        f"{robot.name}.{backend}.txt"
        for robot in ROBOTS
        for backend in backend_stack.BACKENDS
    }
    assert {path.name for path in REFERENCES.iterdir()} == expected


def summary_of(folder, urdf):
    run_dir = folder / "run"
    run_dir.mkdir(parents=True)
    (run_dir / "robot.urdf").write_text(urdf, encoding="utf-8")
    (run_dir / "rsp.yaml").write_text(
        f"path: '{(run_dir / 'controllers.yaml').as_posix()}'\n", encoding="utf-8"
    )
    return run_folder_summary(run_dir, {run_dir: "<run>"})


@pytest.fixture
def reference(tmp_path, monkeypatch):
    monkeypatch.delenv(UPDATE_ENV, raising=False)
    path = tmp_path / "reference.txt"
    path.write_text(summary_of(tmp_path / "before", URDF), "utf-8", newline="\n")
    return path


def test_another_temporary_folder_still_matches(reference, tmp_path):
    check_reference(summary_of(tmp_path / "after", URDF), reference)


@pytest.mark.parametrize(
    "before, after",
    [
        ('upper="1.0"', 'upper="1.5"'),
        ("some/Plugin", "other/Plugin"),
        (
            '<joint name="first"><command_interface name="position"/></joint>\n'
            '    <joint name="second"><command_interface name="position"/></joint>',
            '<joint name="second"><command_interface name="position"/></joint>\n'
            '    <joint name="first"><command_interface name="position"/></joint>',
        ),
    ],
    ids=["joint limit", "plugin", "joint order"],
)
def test_a_change_fails_with_a_diff(reference, tmp_path, before, after):
    assert before in URDF
    changed = summary_of(tmp_path / "after", URDF.replace(before, after))
    with pytest.raises(AssertionError, match=f"(?s){UPDATE_ENV}=1.*\n@@ "):
        check_reference(changed, reference)


def test_a_missing_reference_fails_until_an_update_writes_it(
    reference, tmp_path, monkeypatch
):
    missing = tmp_path / "missing.txt"
    with pytest.raises(AssertionError, match=f"missing reference.*{UPDATE_ENV}=1"):
        check_reference("content\n", missing)
    assert not missing.exists()
    monkeypatch.setenv(UPDATE_ENV, "1")
    check_reference("content\n", missing)
    assert missing.read_bytes() == b"content\n"

# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_config_generator.testing.reference_files import check_reference
from lucy_config_generator.testing.reference_files import run_folder_summary
from lucy_config_generator.testing.reference_files import UPDATE_ENV
import pytest

URDF = """<robot name="arm">
  <ros2_control name="arm_system" type="system">
    <hardware><plugin>some/Plugin</plugin></hardware>
    <joint name="first"><command_interface name="position"/></joint>
    <joint name="second"><command_interface name="position"/></joint>
  </ros2_control>
  <joint name="first" type="revolute"><limit lower="-1.0" upper="1.0"/></joint>
</robot>
"""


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

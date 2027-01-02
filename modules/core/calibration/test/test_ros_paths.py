# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import pytest

pytest.importorskip("ament_index_python")

from lucy_calibration.ros import paths  # noqa: E402,I100


@pytest.fixture(autouse=True)
def no_lucy_workspace(monkeypatch):
    monkeypatch.delenv("LUCY_WORKSPACE", raising=False)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    robot = tmp_path / "ws" / "modules" / "robots" / "arm_urdf"
    robot.mkdir(parents=True)
    share = tmp_path / "ws" / "install" / "arm_urdf" / "share" / "arm_urdf"
    share.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(paths, "get_package_share_directory", lambda name: str(share))
    return robot, share


def test_robot_root_is_the_source_package_next_to_the_install_tree(workspace):
    robot, _share = workspace
    assert paths.resolve_robot_root("arm_urdf") == robot


def test_robot_root_prefers_the_package_under_the_current_directory(
    tmp_path, workspace
):
    local = tmp_path / "modules" / "robots" / "arm_urdf"
    local.mkdir(parents=True)
    assert paths.resolve_robot_root("arm_urdf") == local


def test_robot_root_falls_back_to_the_share_dir_without_a_source_tree(
    tmp_path, monkeypatch
):
    share = tmp_path / "opt" / "share" / "arm_urdf"
    share.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(paths, "get_package_share_directory", lambda name: str(share))
    assert paths.resolve_robot_root("arm_urdf") == share


def test_a_robot_without_a_ros_package_is_found_in_the_workspace_of_lucyd(
    tmp_path, monkeypatch
):
    def not_a_package(name):
        raise LookupError(name)

    robot = tmp_path / "modules" / "robots" / "my_arm"
    unit_folder = tmp_path / "modules" / "backends" / "hardware"
    robot.mkdir(parents=True)
    unit_folder.mkdir(parents=True)
    monkeypatch.chdir(unit_folder)
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(paths, "get_package_share_directory", not_a_package)
    assert paths.resolve_robot_root("my_arm") == robot

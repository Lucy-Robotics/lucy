# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import pytest

pytest.importorskip("rclpy")

from lucy_config_pipeline.ros import main  # noqa: E402,I100


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    robot = tmp_path / "ws" / "modules" / "robots" / "arm_urdf"
    (robot / "config").mkdir(parents=True)
    (robot / "config" / "robot_definition.yaml").write_text(
        "robot_name: arm\n", encoding="utf-8"
    )
    host = tmp_path / "ws" / "modules" / main.FIRMWARES / "host"
    host.mkdir(parents=True)
    (host / "Cargo.toml").touch()
    share = tmp_path / "ws" / "install" / "arm_urdf" / "share" / "arm_urdf"
    share.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "get_package_share_directory", lambda name: str(share))
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    monkeypatch.delenv("LUCY_WORKSPACE", raising=False)
    return robot


def test_pipeline_paths_use_the_seeded_user_config_dir(tmp_path, workspace):
    config_dir = tmp_path / "user" / "hardware"
    paths = main._resolve_paths("arm_urdf", str(config_dir))
    assert paths.config_dir == config_dir
    assert (config_dir / "active.yaml").is_file()
    assert paths.robot_root == workspace
    assert paths.workspace_src == tmp_path / "ws" / "modules"
    assert paths.urdf_xacro.name == "robot.urdf.xacro"
    assert paths.defaults_dir == workspace / "config" / "hardware"


def test_an_installed_lucy_uses_the_robot_folder_of_lucyd(tmp_path, monkeypatch):
    robot = tmp_path / "share" / "lucy" / "modules" / "robots" / "arm_urdf"
    robot.mkdir(parents=True)
    host = tmp_path / "share" / "lucy" / "modules" / main.FIRMWARES / "host"
    host.mkdir(parents=True)
    (host / "module.toml").touch()
    monkeypatch.setenv("LUCY_WORKSPACE", str(tmp_path / "share" / "lucy"))
    assert (
        main._infer_robot_source_root("arm_urdf", tmp_path / "share" / "arm_urdf")
        == robot
    )
    assert main._find_workspace_src(robot) is None

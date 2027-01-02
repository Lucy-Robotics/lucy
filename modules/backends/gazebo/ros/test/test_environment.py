# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import os
import sys

from lucy_gazebo import environment
from lucy_gazebo import sim
import pytest


@pytest.fixture(autouse=True)
def prefixes(monkeypatch):
    monkeypatch.setattr(environment, "get_package_prefix", lambda name: f"/opt/{name}")


def test_plugins_of_the_environment_come_before_the_ones_of_the_packages():
    path = environment.gz_plugin_path({"GZ_SIM_SYSTEM_PLUGIN_PATH": "/env/plugins"})
    assert path.split(os.pathsep) == [
        "/env/plugins",
        os.path.join("/opt/gz_ros2_control", "lib"),
        os.path.join("/opt/lucy_gazebo_plugins", "lib"),
    ]
    assert not environment.gz_plugin_path({}).startswith(os.pathsep)


def test_each_instance_gets_its_own_runtime_folder(tmp_path):
    env = environment.simulator_env({"HOME": "/home/me"}, tmp_path / "arm")
    runtime = tmp_path / "arm" / "xdg"
    assert env["XDG_RUNTIME_DIR"] == str(runtime)
    assert runtime.is_dir()
    assert env["HOME"] == "/home/me"
    assert "__EGL_VENDOR_LIBRARY_FILENAMES" not in env


@pytest.mark.skipif(sys.platform == "win32", reason="Windows folders have no mode")
def test_only_the_user_can_open_the_runtime_folder(tmp_path):
    environment.simulator_env({}, tmp_path)
    assert (tmp_path / "xdg").stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("mode", ["Jetson", "nvidia"])
def test_an_nvidia_machine_renders_with_its_own_driver(tmp_path, mode):
    env = environment.simulator_env({"LUCY_GPU_MODE": mode}, tmp_path)
    assert env["__EGL_VENDOR_LIBRARY_FILENAMES"].endswith("10_nvidia.json")
    assert env["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"


@pytest.mark.parametrize("platform, egl", [("linux", True), ("darwin", False)])
def test_the_server_replaces_the_process_without_a_window(
    tmp_path, monkeypatch, platform, egl
):
    calls = []
    monkeypatch.setattr(sim.sys, "platform", platform)
    monkeypatch.setattr(sim.os, "execvpe", lambda *args: calls.append(args))
    sim.main([str(tmp_path)])
    program, command, env = calls[0]
    assert program == command[0] == "gz"
    assert {"-s", "-r"} <= set(command)
    assert ("--headless-rendering" in command) is egl
    assert command[-1] == str(tmp_path / "world.sdf")
    assert env["XDG_RUNTIME_DIR"] == str(tmp_path / "xdg")

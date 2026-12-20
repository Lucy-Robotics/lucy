# Copyright 2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""lucy.launch.py argument rules: backend / headless / domain_id and the robot's bridge."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_LAUNCH_DIR = Path(__file__).resolve().parents[1] / "launch"

DEFAULTS = {
    "backend": "emulator",
    "headless": "false",
    "rviz": "false",
    "web_ros_api": "true",
    "domain_id": "0",
    "robot_package": "inmoov_urdf",
}


def _load_launch_module(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name.replace(".", "_"), _LAUNCH_DIR / file_name
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except ModuleNotFoundError as exc:
        pytest.skip(f"ROS launch deps missing: {exc}")
    return mod


@pytest.fixture(scope="module")
def mod():
    return _load_launch_module("lucy.launch.py")


@pytest.fixture(scope="module")
def web():
    return _load_launch_module("web_ros_api.launch.py")


@pytest.fixture(autouse=True)
def every_module_installed(mod, monkeypatch):
    monkeypatch.setattr(mod, "get_package_share_directory", lambda package: package)


@pytest.fixture
def robot(mod, tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "_robot_root", lambda _package: tmp_path)

    def declare(text: str) -> None:
        (tmp_path / "config").mkdir(exist_ok=True)
        (tmp_path / "config" / "control.launch.yaml").write_text(text)

    return declare


def _context(**overrides):
    from launch import LaunchContext

    context = LaunchContext()
    context.launch_configurations.update({**DEFAULTS, **overrides})
    return context


def _applied(mod, **overrides):
    """Run _apply_launch_settings' actions; return (launch configurations, env)."""
    context = _context(**overrides)
    for action in mod._apply_launch_settings(context):
        action.execute(context)
    return context.launch_configurations, context.environment


@pytest.mark.parametrize(
    "backend, gazebo, mock",
    [("emulator", "false", "true"), ("gazebo", "true", "false")],
)
def test_backend_drives_gazebo_and_mock_without_a_bridge(
    mod, robot, backend, gazebo, mock
):
    robot("bridge: host\n")
    configs, env = _applied(mod, backend=backend)
    assert configs["use_gazebo"] == gazebo
    assert configs["use_mock_hardware"] == mock
    assert env["LUCY_BRIDGE"] == ""


def test_bridge_argument_is_refused_with_where_it_moved(mod, robot):
    robot("bridge: host\n")
    with pytest.raises(RuntimeError, match="config/control.launch.yaml"):
        mod.launch_settings(_context(backend="emulator", bridge="mcu_bridge"))


def test_domain_id_is_exported(mod):
    _, env = _applied(mod, domain_id="07")
    assert env["ROS_DOMAIN_ID"] == "7"


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"headless": "true"}, "only applies to backend:=gazebo"),
        ({"backend": "gazebo", "headless": "maybe"}, "must be true or false"),
        ({"domain_id": "102"}, "from 0 to 101"),
        ({"domain_id": "-1"}, "from 0 to 101"),
        ({"domain_id": "abc"}, "from 0 to 101"),
        ({"robot_package": ""}, "no robot-description package"),
    ],
)
def test_invalid_arguments_raise(mod, overrides, message):
    with pytest.raises(RuntimeError, match=message):
        mod.launch_settings(_context(**overrides))


@pytest.mark.parametrize(
    "overrides, module",
    [({"rviz": "true"}, "ros_gui"), ({"backend": "gazebo"}, "gazebo")],
)
def test_a_missing_module_is_named_in_the_error(mod, monkeypatch, overrides, module):
    def missing(package):
        raise mod.PackageNotFoundError(package)

    monkeypatch.setattr(mod, "get_package_share_directory", missing)
    with pytest.raises(RuntimeError, match=f"lucy add {module}"):
        mod.launch_settings(_context(**overrides))


@pytest.fixture
def mujoco_installed(mod, monkeypatch):
    monkeypatch.setattr(mod, "get_package_share_directory", lambda package: package)


@pytest.mark.parametrize("headless", ["true", "false"])
def test_mujoco_takes_the_place_of_the_robot_bridge(
    mod, robot, mujoco_installed, headless
):
    robot("bridge: host\n")
    configs, env = _applied(mod, backend="mujoco", headless=headless)
    assert configs["use_gazebo"] == "false"
    assert configs["use_mock_hardware"] == "false"
    assert env["LUCY_BRIDGE"] == "mujoco"
    assert env["LUCY_HEADLESS"] == headless


def test_mujoco_without_its_module_names_the_module_to_add(mod, monkeypatch):
    def missing(package):
        raise mod.PackageNotFoundError(package)

    monkeypatch.setattr(mod, "get_package_share_directory", missing)
    with pytest.raises(RuntimeError, match="lucy add mujoco"):
        mod.launch_settings(_context(backend="mujoco"))


@pytest.fixture
def linux_egl(mod, monkeypatch, tmp_path):
    monkeypatch.setattr(mod.sys, "platform", "linux")
    monkeypatch.delenv("__EGL_VENDOR_LIBRARY_FILENAMES", raising=False)
    vendors = tmp_path / "egl_vendor.d"
    vendors.mkdir()
    monkeypatch.setattr(mod, "EGL_VENDOR_DIRS", (str(vendors),))
    return vendors


def test_headless_gazebo_without_an_egl_driver_names_the_mesa_packages(mod, linux_egl):
    with pytest.raises(
        RuntimeError, match="sudo apt install libegl-mesa0 libgl1-mesa-dri"
    ):
        mod.launch_settings(_context(backend="gazebo", headless="true"))


def test_headless_mujoco_draws_nothing_so_it_needs_no_egl_driver(
    mod, linux_egl, mujoco_installed
):
    settings = mod.launch_settings(_context(backend="mujoco", headless="true"))
    assert settings["bridge"] == "mujoco"


def test_headless_gazebo_starts_with_a_system_egl_driver(mod, linux_egl):
    (linux_egl / "50_mesa.json").write_text("{}")

    assert (
        mod.launch_settings(_context(backend="gazebo", headless="true"))["backend"]
        == "gazebo"
    )


def test_a_forced_egl_vendor_skips_the_driver_check(mod, linux_egl, monkeypatch):
    monkeypatch.setenv(
        "__EGL_VENDOR_LIBRARY_FILENAMES", "/usr/share/glvnd/egl_vendor.d/10_nvidia.json"
    )

    assert (
        mod.launch_settings(_context(backend="gazebo", headless="true"))["backend"]
        == "gazebo"
    )


@pytest.mark.parametrize("value", ["mock", "sim", "real", ""])
def test_the_old_mode_argument_is_refused_with_its_replacement(mod, value):
    with pytest.raises(RuntimeError, match=r"emulator\|gazebo\|mujoco\|hardware"):
        mod._apply_launch_settings(_context(mode=value))


@pytest.mark.parametrize("backend", ["", "real", "mock", "Hardware", " hardware"])
def test_an_unknown_backend_is_refused(mod, backend):
    with pytest.raises(RuntimeError, match="must be one of emulator, gazebo, mujoco"):
        mod._apply_launch_settings(_context(backend=backend))


def _declared(module):
    from launch.actions import DeclareLaunchArgument

    return {
        entity.name: entity
        for entity in module.generate_launch_description().entities
        if isinstance(entity, DeclareLaunchArgument)
    }


def test_backend_defaults_to_the_emulator_and_is_limited_to_its_choices(mod):
    from launch.utilities import perform_substitutions

    backend = _declared(mod)["backend"]
    assert backend.choices == ["emulator", "gazebo", "mujoco", "hardware"]
    assert perform_substitutions(_context(), backend.default_value) == "emulator"


def _web_ros_api_include(module):
    from launch.actions import IncludeLaunchDescription

    return next(
        entity
        for entity in module.generate_launch_description().entities
        if isinstance(entity, IncludeLaunchDescription)
        and "web_ros_api" in str(entity.launch_description_source.location)
    )


def test_web_ros_api_runs_by_default(mod):
    assert _declared(mod)["web_ros_api"].choices == ["true", "false"]
    assert _web_ros_api_include(mod).condition.evaluate(_context()) is True


def test_web_ros_api_false_leaves_lucy_api_and_the_config_pipeline_to_lucyd(mod):
    assert (
        _web_ros_api_include(mod).condition.evaluate(_context(web_ros_api="false"))
        is False
    )


def test_web_ros_api_needs_an_explicit_backend(web):
    backend = _declared(web)["backend"]
    assert backend.choices == ["emulator", "gazebo", "mujoco", "hardware"]
    assert backend.default_value is None


def test_addons_start_their_nodes_and_their_launch_files(mod, monkeypatch, tmp_path):
    from launch.actions import IncludeLaunchDescription
    from launch_ros.actions import Node

    launch_file = tmp_path / "lucy_device_camera" / "launch" / "device_camera.launch.py"
    launch_file.parent.mkdir(parents=True)
    launch_file.write_text(
        "from launch import LaunchDescription\n"
        "def generate_launch_description():\n"
        "    return LaunchDescription([])\n"
    )
    index = {
        "lucy_core_nodes": {"lucy_teleop_gamepad": "gamepad"},
        "lucy_core_launches": {"lucy_device_camera": "device_camera.launch.py"},
    }
    monkeypatch.setattr(mod, "get_resources", lambda resource: index[resource])
    monkeypatch.setattr(
        mod, "get_resource", lambda resource, package: (index[resource][package], "")
    )
    monkeypatch.setattr(mod, "get_package_share_directory", lambda p: tmp_path / p)

    context = _context()
    node, launch = mod._module_nodes(context)

    assert isinstance(node, Node)
    assert node.node_package == "lucy_teleop_gamepad"
    assert isinstance(launch, IncludeLaunchDescription)
    launch.launch_description_source.get_launch_description(context)
    assert launch.launch_description_source.location == str(launch_file)


@pytest.mark.parametrize("value, started", [("true", True), ("false", False)])
def test_module_nodes_can_be_left_to_lucyd(mod, value, started):
    from launch import LaunchContext
    from launch.actions import OpaqueFunction

    action = next(
        entity
        for entity in mod.generate_launch_description().entities
        if isinstance(entity, OpaqueFunction) and entity.condition is not None
    )
    context = LaunchContext()
    context.launch_configurations["module_nodes"] = value

    assert action.condition.evaluate(context) is started


def test_hardware_is_refused_with_the_lucyd_command(mod, robot):
    robot("bridge: host\n")
    with pytest.raises(RuntimeError, match="not a lucy_bringup backend") as error:
        mod.launch_settings(_context(backend="hardware"))
    assert "lucyctl -- start" in str(error.value)
    assert "--arg" in str(error.value)


@pytest.mark.parametrize("backend", ["emulator", "gazebo", "mujoco"])
def test_other_backends_are_not_refused(mod, robot, backend):
    robot("bridge: host\n")
    assert mod.launch_settings(_context(backend=backend))["backend"] == backend


def test_web_ros_api_refuses_hardware(web):
    with pytest.raises(RuntimeError, match="web_ros_api.launch.py: hardware is not"):
        web._refuse_hardware(_context(backend="hardware"))
    web._refuse_hardware(_context(backend="emulator"))


@pytest.mark.parametrize("file_name", ["lucy.launch.py", "web_ros_api.launch.py"])
def test_the_hardware_guard_comes_before_every_process_or_include(file_name):
    from launch.actions import (
        DeclareLaunchArgument,
        ExecuteProcess,
        GroupAction,
        IncludeLaunchDescription,
        OpaqueFunction,
        RegisterEventHandler,
        SetEnvironmentVariable,
    )
    from launch_ros.actions import Node

    entities = _load_launch_module(file_name).generate_launch_description().entities
    names = [
        getattr(getattr(e, "_OpaqueFunction__function", None), "__name__", "")
        for e in entities
    ]
    guard = (
        names.index("_apply_launch_settings")
        if file_name == "lucy.launch.py"
        else names.index("_refuse_hardware")
    )
    assert all(isinstance(e, DeclareLaunchArgument) for e in entities[:guard])
    side_effects = (
        ExecuteProcess,
        GroupAction,
        IncludeLaunchDescription,
        Node,
        RegisterEventHandler,
        SetEnvironmentVariable,
    )
    assert any(isinstance(e, side_effects) for e in entities[guard + 1 :])
    assert not any(isinstance(e, side_effects) for e in entities[:guard])
    assert isinstance(entities[guard], OpaqueFunction)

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


@pytest.mark.parametrize(
    "declared, bridge",
    [("bridge: host\n", "host"), ("bridge: MCU_BRIDGE\n", "mcu_bridge")],
)
def test_real_hardware_runs_the_bridge_the_robot_package_names(
    mod, robot, declared, bridge
):
    robot("urdf_path: description/urdf/robot.urdf.xacro\n" + declared)
    configs, env = _applied(mod, backend="hardware")
    assert configs["use_gazebo"] == "false"
    assert configs["use_mock_hardware"] == "false"
    assert env["LUCY_BRIDGE"] == bridge


@pytest.mark.parametrize(
    "declared, message",
    [
        ("urdf_path: description/urdf/robot.urdf.xacro\n", "to name its bridge"),
        ("bridge: usb\n", "not 'usb'"),
    ],
)
def test_real_hardware_needs_the_robot_package_to_name_a_known_bridge(
    mod, robot, declared, message
):
    robot(declared)
    with pytest.raises(RuntimeError, match=message):
        mod.launch_settings(_context(backend="hardware"))


def test_a_robot_package_without_control_launch_yaml_cannot_run_real_hardware(
    mod, robot
):
    with pytest.raises(RuntimeError, match="to name its bridge"):
        mod.launch_settings(_context(backend="hardware"))


def test_bridge_argument_is_refused_with_where_it_moved(mod, robot):
    robot("bridge: host\n")
    with pytest.raises(RuntimeError, match="config/control.launch.yaml"):
        mod.launch_settings(_context(backend="hardware", bridge="mcu_bridge"))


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


def test_rviz_without_the_ros_gui_module_names_the_module_to_add(mod, monkeypatch):
    def missing(package):
        raise mod.PackageNotFoundError(package)

    monkeypatch.setattr(mod, "get_package_share_directory", missing)
    with pytest.raises(RuntimeError, match="lucy add ros_gui"):
        mod.launch_settings(_context(rviz="true"))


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


def test_web_ros_api_needs_an_explicit_backend(web):
    backend = _declared(web)["backend"]
    assert backend.choices == ["emulator", "gazebo", "mujoco", "hardware"]
    assert backend.default_value is None


@pytest.mark.parametrize(
    "backend, real",
    [
        ("emulator", "false"),
        ("gazebo", "false"),
        ("mujoco", "false"),
        ("hardware", "true"),
    ],
)
def test_only_the_hardware_backend_calibrates_the_physical_arm(web, backend, real):
    context = _context(backend=backend)
    for action in web._derive_real(context):
        action.execute(context)
    assert context.launch_configurations["real"] == real


OAK_YAML = "cameras:\n  - topic: /oak/rgb/image_raw\n"


@pytest.mark.parametrize(
    "backend, text, installed, expected",
    [
        ("hardware", OAK_YAML, True, "IncludeLaunchDescription"),
        ("hardware", OAK_YAML, False, "LogInfo"),
        ("hardware", "cameras:\n  - topic: /ext_camera/jpg\n", True, None),
        ("hardware", "", True, None),
        ("emulator", OAK_YAML, True, None),
    ],
)
def test_oak_camera_starts_only_when_the_real_robot_lists_it(
    mod, tmp_path, monkeypatch, backend, text, installed, expected
):
    def share(package):
        if not installed:
            raise mod.PackageNotFoundError(package)
        return str(tmp_path)

    monkeypatch.setattr(mod, "get_package_share_directory", share)
    (tmp_path / "active.yaml").write_text(text)
    actions = mod._oak_camera(_context(backend=backend, config_dir=str(tmp_path)))
    assert [type(a).__name__ for a in actions] == ([expected] if expected else [])

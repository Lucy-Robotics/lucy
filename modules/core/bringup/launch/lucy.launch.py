#!/usr/bin/env python3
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

"""
Single entry bringup for Lucy: web panel APIs, ros2_control stack, optional RViz / simulator.

Always starts ``web_ros_api`` (lucy_api + lucy_config_pipeline). Invalid argument
combinations raise a ``RuntimeError`` naming the fix before anything starts.

Arguments:
---------
- ``backend`` (default ``emulator``): ``emulator`` runs ros2_control on mock hardware (no
  robot, no simulator); ``gazebo`` runs the robot package's Gazebo stack; ``mujoco``
  simulates its servos with physics behind the hardware interface (``lucy_mujoco``); ``hardware``
  drives the physical robot through the host firmware its robot package names with ``bridge:`` in
  ``config/control.launch.yaml`` (fork the package to drive it another way): ``host``
  drives USB-serial Feetech servos from the host (``lucy_host``, one per
  ros2_control node); ``mcu_bridge`` relays to the microcontroller boards of the active
  hardware YAML (``lucy_mcu_bridge``, one per board).
  ``lucy_control_supervisor`` starts them with ``ros2 run`` and restarts them with the stack.
- ``rviz`` (default ``false``): RViz2 with the robot package's config (sim time in ``gazebo``).
- ``headless`` (default ``false``, simulators only): no window. With ``backend:=gazebo``,
  server-only gz-sim with EGL rendering, so camera sensors keep producing frames without
  an X server.
- ``domain_id`` (default ``$ROS_DOMAIN_ID``, else ``0``): ROS_DOMAIN_ID (0-101) of every
  process this launch starts. Run tools beside it (rqt, ``ros2 topic``, lucy-cli) with
  the same ``ROS_DOMAIN_ID`` to see the graph. One domain per robot on a shared network.
- ``robot_package``, ``config_dir``, ``urdf_path``, ``base_path``, ``controllers_yaml``:
  robot selection and path overrides (empty = robot package defaults).

Examples::

    ros2 launch lucy_bringup lucy.launch.py rviz:=true
    ros2 launch lucy_bringup lucy.launch.py backend:=gazebo headless:=true
    ros2 launch lucy_bringup lucy.launch.py backend:=hardware robot_package:=so_arm101_urdf
    ros2 launch lucy_bringup lucy.launch.py backend:=hardware domain_id:=3

"""

import os
from pathlib import Path
import sys

from ament_index_python.packages import (
    get_package_share_directory,
    PackageNotFoundError,
)
from ament_index_python.resources import get_resource, get_resources
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import GroupAction
from launch.actions import IncludeLaunchDescription
from launch.actions import LogInfo
from launch.actions import OpaqueFunction
from launch.actions import SetEnvironmentVariable
from launch.actions import SetLaunchConfiguration
from launch.conditions import IfCondition
from launch.conditions import UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command
from launch.substitutions import EnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare
from lucy_config_generator.data_dir import resolve_config_dir
from lucy_config_generator.ensure import ensure_generated
from lucy_config_generator.robot_paths import load_robot_launch_defaults
from lucy_config_generator.robot_paths import robot_description_paths
from lucy_config_generator.sim_meshes import ensure_sim_meshes
from lucy_config_generator.stack_inputs import StackInputs
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from android.fast_cores import pinned_on_android  # noqa: E402, I100

CORE_NODES = "lucy_core_nodes"

BACKENDS = ("emulator", "gazebo", "mujoco", "hardware")
SIMULATORS = ("gazebo", "mujoco")
BRIDGES = ("host", "mcu_bridge")
# Highest ROS_DOMAIN_ID that stays clear of ephemeral ports on every platform.
MAX_DOMAIN_ID = 101
EGL_VENDOR_DIRS = (
    "/etc/glvnd/egl_vendor.d",
    "/usr/share/glvnd/egl_vendor.d",
    "/run/opengl-driver/share/glvnd/egl_vendor.d",
)
_TRUE = ("true", "1", "yes")
_FALSE = ("false", "0", "no")


def _infer_robot_source_root(robot_package: str, share_dir: str) -> Path:
    """Prefer the repo's modules/robots/ tree (pipeline writes) over install share."""
    cwd_candidate = Path.cwd() / "modules" / "robots" / robot_package
    if cwd_candidate.is_dir():
        return cwd_candidate
    share = Path(share_dir)
    for parent in share.parents:
        if parent.name == "install":
            src_candidate = parent.parent / "modules" / "robots" / robot_package
            if src_candidate.is_dir():
                return src_candidate
    return share


def _discover_robot_packages():
    """
    List installed robot-description packages (launch/control.launch.py + description/).

    Identifies URDF/robot packages via their shared
    layout, so the bringup can auto-select when only one is present.
    """
    from ament_index_python.packages import get_packages_with_prefixes

    found = []
    for pkg, prefix in get_packages_with_prefixes().items():
        share = Path(prefix) / "share" / pkg
        if (share / "launch" / "control.launch.py").is_file() and (
            share / "description"
        ).is_dir():
            found.append(pkg)
    return sorted(found)


def _default_robot_package():
    """
    Auto-pick the sole robot package; prefer so_arm101_urdf when several are built.

    Returns an empty string when none is discovered, leaving ``robot_package``
    unset so ``_validate_lucy_launch`` can fail with a clear message instead of
    silently assuming a package that is not installed.
    """
    pkgs = _discover_robot_packages()
    if len(pkgs) == 1:
        return pkgs[0]
    if "so_arm101_urdf" in pkgs:
        return "so_arm101_urdf"
    if pkgs:
        return pkgs[0]
    return ""


def _robot_root(robot_package: str) -> Path:
    return _infer_robot_source_root(
        robot_package, get_package_share_directory(robot_package)
    )


def _resolve_robot_paths(context):
    """
    Fill urdf_path / base_path / controllers_yaml from the selected robot_package.

    Prefers ``config/control.launch.yaml`` in the robot package (relative paths
    resolved against the package root). Falls back to the historical
    ``description/urdf/inmoov.urdf.xacro`` layout when that file is absent.

    Explicit ``urdf_path`` / ``base_path`` / ``controllers_yaml`` overrides
    (non-empty) are left untouched.
    """
    robot_package = LaunchConfiguration("robot_package").perform(context).strip()
    if not robot_package:
        # _validate_lucy_launch already raised; nothing to resolve.
        return []
    robot_root = _robot_root(robot_package)
    urdf_path, base_path = robot_description_paths(robot_root)
    # RViz and the simulators cannot read the committed meshopt GLBs.
    if LaunchConfiguration("backend").perform(context) in SIMULATORS or _flag(
        context, "rviz"
    ):
        base_path = ensure_sim_meshes(robot_package, robot_root) or base_path

    config_dir = resolve_config_dir(
        robot_package, LaunchConfiguration("config_dir").perform(context)
    )
    inputs = StackInputs.generated(
        ensure_generated(config_dir, robot_root, robot_package)
    )

    defaults = {
        "urdf_path": str(urdf_path),
        # Goes into a file:// URI in the xacro, so it must be posix.
        "base_path": base_path.as_posix(),
        "controllers_yaml": str(inputs.controllers_yaml),
    }
    actions = [
        SetLaunchConfiguration("config_dir", str(config_dir)),
        SetLaunchConfiguration(
            "generated_xacro_args",
            "".join(f" {arg}" for arg in inputs.xacro_mappings()),
        ),
    ]
    for key, default_value in defaults.items():
        if not LaunchConfiguration(key).perform(context).strip():
            actions.append(SetLaunchConfiguration(key, default_value))
    return actions


def _has_egl_driver() -> bool:
    if not sys.platform.startswith("linux") or os.environ.get(
        "__EGL_VENDOR_LIBRARY_FILENAMES"
    ):
        return True
    return any(
        Path(directory).is_dir() and any(Path(directory).glob("*.json"))
        for directory in EGL_VENDOR_DIRS
    )


def _flag(context, name: str) -> bool:
    value = LaunchConfiguration(name).perform(context).strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RuntimeError(f"lucy.launch.py: {name}:={value!r} must be true or false.")


def launch_settings(context) -> dict:
    """
    Read and check the launch settings against backend.

    backend, headless, domain_id and robot_package are checked, and
    backend:=hardware reads the bridge its robot package names.
    """
    # ros2 launch ignores unknown arguments: the old one would silently run the default.
    if "mode" in context.launch_configurations:
        raise RuntimeError(
            f"lucy.launch.py: mode:={context.launch_configurations['mode']} is no longer "
            f"an argument. Use backend:={'|'.join(BACKENDS)} instead."
        )
    backend = LaunchConfiguration("backend").perform(context)
    if backend not in BACKENDS:
        raise RuntimeError(
            f"lucy.launch.py: backend:={backend!r} must be one of {', '.join(BACKENDS)}."
        )
    bridge_arg = LaunchConfiguration("bridge", default="").perform(context).strip()
    domain_id = LaunchConfiguration("domain_id").perform(context).strip()
    robot_package = LaunchConfiguration("robot_package").perform(context).strip()

    if bridge_arg:
        raise RuntimeError(
            f"lucy.launch.py: bridge:={bridge_arg} is no longer an argument: the robot "
            "package names its bridge in config/control.launch.yaml. Drop bridge:=."
        )
    if _flag(context, "headless") and backend not in SIMULATORS:
        raise RuntimeError(
            "lucy.launch.py: headless:=true only applies to "
            f"backend:={'|'.join(SIMULATORS)} (got backend:={backend})."
        )
    if not domain_id.isdigit() or int(domain_id) > MAX_DOMAIN_ID:
        raise RuntimeError(
            f"lucy.launch.py: domain_id:={domain_id!r} must be an integer "
            f"from 0 to {MAX_DOMAIN_ID}."
        )
    if not robot_package:
        raise RuntimeError(
            "lucy.launch.py: no robot-description package found in the workspace "
            "(expected one with launch/control.launch.py + description/, e.g. "
            "so_arm101_urdf). Clone/build a robot package, or pass one "
            "explicitly with robot_package:=<pkg>."
        )
    if _flag(context, "rviz"):
        try:
            get_package_share_directory("rviz2")
        except PackageNotFoundError:
            raise RuntimeError(
                "lucy.launch.py: rviz:=true needs RViz, run `lucy add ros_gui`."
            ) from None
    if backend == "mujoco":
        try:
            get_package_share_directory("lucy_mujoco")
        except PackageNotFoundError:
            raise RuntimeError(
                "lucy.launch.py: backend:=mujoco needs MuJoCo, run `lucy add mujoco`."
            ) from None
    if backend == "gazebo" and _flag(context, "headless") and not _has_egl_driver():
        raise RuntimeError(
            "lucy.launch.py: headless:=true Gazebo renders through a system EGL "
            "driver and none is installed. Install Mesa: sudo apt install "
            "libegl-mesa0 libgl1-mesa-dri (or: sudo dnf install mesa-libEGL "
            "mesa-dri-drivers / sudo pacman -S mesa)."
        )
    bridge = "mujoco" if backend == "mujoco" else ""
    if backend == "hardware":
        declared = load_robot_launch_defaults(_robot_root(robot_package))
        bridge = declared.get("bridge", "").lower()
        if bridge not in BRIDGES:
            raise RuntimeError(
                f"lucy.launch.py: backend:=hardware needs {robot_package}/config/"
                "control.launch.yaml to name its bridge: host (USB-serial servos "
                "driven from this host) or mcu_bridge (microcontroller boards)"
                + (f", not {bridge!r}." if bridge else ".")
            )
    return {
        "backend": backend,
        "bridge": bridge,
        "domain_id": str(int(domain_id)),
        "robot_package": robot_package,
    }


def _apply_launch_settings(context):
    """
    Validate the arguments, then derive what the rest of the launch reads.

    Internal configurations: ``use_gazebo`` / ``use_mock_hardware``.
    Environment, set before any process starts so every child inherits it:
    ``ROS_DOMAIN_ID``, ``LUCY_BRIDGE`` for lucy_control_supervisor (it starts the
    bridge firmwares, or the simulator in their place) and ``LUCY_HEADLESS`` for the
    simulator.
    """
    settings = launch_settings(context)
    backend = settings["backend"]
    bridge = settings["bridge"] or "none"
    return [
        SetLaunchConfiguration(
            "use_gazebo", "true" if backend == "gazebo" else "false"
        ),
        SetLaunchConfiguration(
            "use_mock_hardware", "true" if backend == "emulator" else "false"
        ),
        SetEnvironmentVariable("ROS_DOMAIN_ID", settings["domain_id"]),
        SetEnvironmentVariable("LUCY_BRIDGE", settings["bridge"]),
        SetEnvironmentVariable(
            "LUCY_HEADLESS", "true" if _flag(context, "headless") else "false"
        ),
        LogInfo(
            msg=(
                f"lucy.launch: robot_package={settings['robot_package']} backend={backend} "
                f"bridge={bridge} ROS_DOMAIN_ID={settings['domain_id']}"
            )
        ),
    ]


def _oak_camera(context):
    """On the hardware backend, start the OAK-D when the hardware YAML lists an OAK camera."""
    if LaunchConfiguration("backend").perform(context) != "hardware":
        return []
    active = Path(LaunchConfiguration("config_dir").perform(context)) / "active.yaml"
    try:
        doc = yaml.safe_load(active.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return []
    cameras = (doc.get("cameras") if isinstance(doc, dict) else None) or []
    if not any(
        str(camera.get("topic", "")).startswith("/oak/")
        for camera in cameras
        if isinstance(camera, dict)
    ):
        return []
    try:
        get_package_share_directory("depthai_ros_driver")
        launch_file = (
            Path(get_package_share_directory("camera_ros")) / "launch" / "oak.launch.py"
        )
    except PackageNotFoundError as missing:
        return [
            LogInfo(
                msg=f"lucy.launch: the OAK camera stays off, {missing} "
                "(Linux only: `lucy add video_stream`)"
            )
        ]
    robot_package = LaunchConfiguration("robot_package").perform(context).strip()
    robot_params = _robot_root(robot_package) / "config" / "oak.yaml"
    arguments = {"params_file": str(robot_params)} if robot_params.is_file() else {}
    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(launch_file)),
            launch_arguments=arguments.items(),
        )
    ]


def generate_launch_description():
    """Generate launch description for Lucy robot system."""
    backend_arg = DeclareLaunchArgument(
        "backend",
        default_value="emulator",
        choices=list(BACKENDS),
        description=(
            "emulator: mock hardware (no robot, no simulator); gazebo: Gazebo; "
            "mujoco: MuJoCo; "
            "hardware: physical robot through the bridge its robot package names"
        ),
    )

    domain_id_arg = DeclareLaunchArgument(
        "domain_id",
        default_value=EnvironmentVariable("ROS_DOMAIN_ID", default_value="0"),
        description=(
            f"ROS_DOMAIN_ID (0-{MAX_DOMAIN_ID}) for every process of this launch. "
            "Tools run beside it need the same ROS_DOMAIN_ID"
        ),
    )

    robot_package_arg = DeclareLaunchArgument(
        "robot_package",
        default_value=_default_robot_package(),
        description=(
            "Robot package: control.launch.py + config paths + RViz config + URDF. "
            "Defaults to the only installed robot package when just one is present, "
            "else so_arm101_urdf."
        ),
    )

    config_dir_arg = DeclareLaunchArgument(
        "config_dir",
        default_value="",
        description=(
            "Hardware config directory (presets, active preset, calibration). Empty -> "
            "$LUCY_CONFIG_DIR, else ${LUCY_DATA_DIR:-${XDG_DATA_HOME:-~/.local/share}/lucy}"
            "/robots/<robot_package>/hardware, seeded from the package's default preset. "
            "Generated files go to ../generated next to it"
        ),
    )

    rviz_arg = DeclareLaunchArgument(
        "rviz",
        default_value="false",
        description="If true: RViz with the robot package config (sim time in backend:=gazebo)",
    )

    headless_arg = DeclareLaunchArgument(
        "headless",
        default_value="false",
        description=(
            "Simulators only: no window. Gazebo runs server-only with EGL rendering "
            "(-s -r --headless-rendering); cameras still work without an X server."
        ),
    )

    urdf_path_arg = DeclareLaunchArgument(
        "urdf_path",
        default_value="",
        description=(
            "Top-level robot xacro. Empty -> value from "
            "<robot_package>/config/control.launch.yaml "
            "(fallback: description/urdf/robot.urdf.xacro)"
        ),
    )
    base_path_arg = DeclareLaunchArgument(
        "base_path",
        default_value="",
        description="xacro base_path. Empty -> <robot_package>/description",
    )
    urdf_path = LaunchConfiguration("urdf_path")
    base_path = LaunchConfiguration("base_path")
    controllers_yaml_arg = DeclareLaunchArgument(
        "controllers_yaml",
        default_value="",
        description=(
            "controllers.yaml path. Empty -> the one generated from config_dir "
            "in ~/.cache/lucy"
        ),
    )

    apply_settings = OpaqueFunction(function=_apply_launch_settings)
    resolve_robot_paths = OpaqueFunction(function=_resolve_robot_paths)

    web_ros_api_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [
                PathJoinSubstitution(
                    [
                        FindPackageShare("lucy_bringup"),
                        "launch",
                        "web_ros_api.launch.py",
                    ]
                )
            ]
        ),
        launch_arguments=[
            ("robot_package", LaunchConfiguration("robot_package")),
            ("config_dir", LaunchConfiguration("config_dir")),
            ("backend", LaunchConfiguration("backend")),
        ],
    )

    controllers_yaml = LaunchConfiguration("controllers_yaml")

    # Set by _apply_launch_settings from backend:=.
    use_gazebo = LaunchConfiguration("use_gazebo")
    use_mock_hardware = LaunchConfiguration("use_mock_hardware")

    robot_description = ParameterValue(
        Command(
            [
                "xacro ",
                urdf_path,
                " base_path:=",
                base_path,
                " use_gazebo_sim:=",
                use_gazebo,
                " use_mock_hardware:=",
                use_mock_hardware,
                " controller_config:=",
                controllers_yaml,
                LaunchConfiguration("generated_xacro_args", default=""),
            ]
        ),
        value_type=str,
    )
    robot_description_dict = {"robot_description": robot_description}

    def _module_nodes(_context):
        return [
            Node(package=package, executable=executable, output="screen")
            for package in sorted(get_resources(CORE_NODES))
            for executable in get_resource(CORE_NODES, package)[0].split()
        ]

    module_nodes = OpaqueFunction(function=_module_nodes)

    robot_state_publisher = Node(
        condition=IfCondition(use_gazebo),
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[
            robot_description_dict,
            {"use_sim_time": use_gazebo},
        ],
    )

    rviz = GroupAction(
        condition=IfCondition(LaunchConfiguration("rviz")),
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    [
                        PathJoinSubstitution(
                            [
                                FindPackageShare(LaunchConfiguration("robot_package")),
                                "launch",
                                "rviz.launch.py",
                            ]
                        )
                    ]
                ),
                launch_arguments=[
                    ("use_sim_time", use_gazebo),
                ],
            ),
        ],
    )

    gazebo = GroupAction(
        condition=IfCondition(use_gazebo),
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    [
                        PathJoinSubstitution(
                            [
                                FindPackageShare(LaunchConfiguration("robot_package")),
                                "launch",
                                "gazebo.launch.py",
                            ]
                        )
                    ]
                ),
                launch_arguments=[
                    ("urdf_path", LaunchConfiguration("urdf_path")),
                    ("base_path", LaunchConfiguration("base_path")),
                    ("controllers_yaml", controllers_yaml),
                    ("headless", LaunchConfiguration("headless")),
                ],
            ),
        ],
    )

    ros2_control_launch = GroupAction(
        condition=UnlessCondition(use_gazebo),
        actions=[
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    [
                        PathJoinSubstitution(
                            [
                                FindPackageShare(LaunchConfiguration("robot_package")),
                                "launch",
                                "control.launch.py",
                            ]
                        )
                    ]
                ),
                launch_arguments=[
                    ("urdf_path", LaunchConfiguration("urdf_path")),
                    ("base_path", LaunchConfiguration("base_path")),
                    ("controllers_yaml", controllers_yaml),
                    ("use_mock_hardware", use_mock_hardware),
                ],
            ),
        ],
    )

    return LaunchDescription(
        [
            backend_arg,
            domain_id_arg,
            robot_package_arg,
            config_dir_arg,
            rviz_arg,
            headless_arg,
            urdf_path_arg,
            base_path_arg,
            controllers_yaml_arg,
            # First: validates, then sets ROS_DOMAIN_ID / LUCY_BRIDGE before any process.
            apply_settings,
            resolve_robot_paths,
            SetEnvironmentVariable(
                "LUCY_CONFIG_DIR", LaunchConfiguration("config_dir")
            ),
            LogInfo(msg="========================================"),
            LogInfo(msg="Starting lucy_bringup lucy.launch.py"),
            LogInfo(msg="========================================"),
            web_ros_api_launch,
            module_nodes,
            robot_state_publisher,
            pinned_on_android(ros2_control_launch),
            rviz,
            gazebo,
            OpaqueFunction(function=_oak_camera),
            LogInfo(msg="========================================"),
        ]
    )

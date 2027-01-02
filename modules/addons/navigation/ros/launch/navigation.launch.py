# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import GroupAction
from launch.actions import IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.conditions import UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import EqualsSubstitution
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

LOCALIZATION = ["map_server", "amcl"]
NAVIGATION = ["controller_server", "planner_server", "behavior_server", "bt_navigator"]


def generate_launch_description():
    share = Path(get_package_share_directory("lucy_navigation"))
    params = str(share / "config" / "nav2_params.yaml")
    behavior_tree = str(share / "behavior_trees" / "nav_to_pose_car.xml")
    slam_launch = (
        Path(get_package_share_directory("slam_toolbox"))
        / "launch"
        / "online_async_launch.py"
    )
    mode = LaunchConfiguration("mode")
    slam = EqualsSubstitution(mode, "slam")

    def nav2(package, executable, extra=()):
        return Node(
            package=package,
            executable=executable,
            name=executable,
            parameters=[params, *extra],
            output="screen",
        )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "mode",
                default_value="slam",
                choices=["slam", "localization"],
                description="slam: build the map while driving; localization: AMCL on a saved map",
            ),
            DeclareLaunchArgument(
                "map",
                default_value="",
                description="Saved map yaml, used in localization mode",
            ),
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(str(slam_launch)),
                condition=IfCondition(slam),
                launch_arguments={
                    "slam_params_file": str(share / "config" / "slam_toolbox.yaml"),
                    "use_sim_time": "false",
                }.items(),
            ),
            GroupAction(
                condition=UnlessCondition(slam),
                actions=[
                    nav2(
                        "nav2_map_server",
                        "map_server",
                        [{"yaml_filename": LaunchConfiguration("map")}],
                    ),
                    nav2("nav2_amcl", "amcl"),
                    Node(
                        package="nav2_lifecycle_manager",
                        executable="lifecycle_manager",
                        name="lifecycle_manager_localization",
                        output="screen",
                        parameters=[{"autostart": True, "node_names": LOCALIZATION}],
                    ),
                ],
            ),
            nav2("nav2_controller", "controller_server"),
            # In slam mode unknown space is drivable: the map grows while driving.
            nav2(
                "nav2_planner",
                "planner_server",
                [{"GridBased.allow_unknown": ParameterValue(slam, value_type=bool)}],
            ),
            nav2("nav2_behaviors", "behavior_server"),
            nav2(
                "nav2_bt_navigator",
                "bt_navigator",
                [{"default_nav_to_pose_bt_xml": behavior_tree}],
            ),
            Node(
                package="nav2_lifecycle_manager",
                executable="lifecycle_manager",
                name="lifecycle_manager_navigation",
                output="screen",
                # 4 s (stock): a saturated planner on the Jetson missed the heartbeat.
                parameters=[
                    {"autostart": True, "node_names": NAVIGATION, "bond_timeout": 10.0}
                ],
            ),
            Node(
                package="lucy_navigation",
                executable="cmd_vel_bridge",
                output="screen",
                parameters=[{"mode": mode}],
            ),
        ]
    )

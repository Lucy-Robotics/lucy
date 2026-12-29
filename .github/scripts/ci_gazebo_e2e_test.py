#!/usr/bin/env python3
"""The Gazebo backend under lucyd: SO-ARM101 in the cube world, driven by the panel."""

from __future__ import annotations

import faulthandler
import os
import subprocess

from ci_graph_checks import check_controllers
from ci_lucyd import (
    join_robot_graph,
    lucyctl,
    lucyd_running,
    print_unit_logs,
    start_lucy,
    stop_lucy,
    wait_for,
)
from ci_panel_checks import exercise_panel
from ci_stack import CLEANUP_TIMEOUT_S, CheckFailed, Ros, check_robot_identity, exit_skipping_ros_teardown, log

ROBOT = "so_arm101_urdf"
WORLD = "cube"
START_TIMEOUT_S = 120.0


def check_clock(ros: Ros) -> None:
    from rclpy.qos import qos_profile_sensor_data
    from rosgraph_msgs.msg import Clock

    seen: list[float] = []
    ros.node.create_subscription(
        Clock, "/clock", lambda msg: seen.append(msg.clock.sec + msg.clock.nanosec / 1e9), qos_profile_sensor_data
    )
    wait_for("/clock advancing by one second", lambda: seen and seen[-1] > seen[0] + 1, START_TIMEOUT_S)
    log("/clock advances")


def check_models() -> None:
    env = {**os.environ, "GZ_PARTITION": ROBOT, "GZ_IP": "127.0.0.1"}
    models = subprocess.run(["gz", "model", "--list"], env=env, capture_output=True, text=True, timeout=30).stdout
    missing = [name for name in (ROBOT, "cube") if name not in models]
    if missing:
        raise CheckFailed(f"{missing} not in the world:\n{models}")
    log("the robot and the cube are in the world")


def check_simulator_gone() -> None:
    world = f"{ROBOT}/world.sdf"
    wait_for(
        "the simulator stopping",
        lambda: subprocess.run(["pgrep", "-f", world], capture_output=True).returncode == 1,
    )
    log("no Gazebo process is left")


def main() -> int:
    if lucyd_running():
        log("FAIL: Lucy already runs in this clone, stop it first")
        return 1
    try:
        start_lucy()
        lucyctl("start", f"lucy.simulation@{ROBOT}:{WORLD}", "--wait")
        ros = join_robot_graph(ROBOT)
        check_clock(ros)
        check_controllers(ros)
        check_robot_identity(ros, ROBOT)
        check_models()
        exercise_panel(ros, ROBOT)
        lucyctl("stop", f"lucy.simulation@{ROBOT}", "--wait")
        check_simulator_gone()
    except Exception as exc:
        log(f"FAIL: {exc}")
        print_unit_logs()
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        stop_lucy()
    log(f"PASS ({ROBOT} in the {WORLD} world)")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())

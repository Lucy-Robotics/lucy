#!/usr/bin/env python3
"""The MuJoCo backend under lucyd: SO-ARM101 driven by the panel."""

from __future__ import annotations

import faulthandler

from ci_gazebo_e2e_test import check_controllers
from ci_lucyd import join_robot_graph, lucyctl, lucyd_running, print_unit_logs, start_lucy, stop_lucy
from ci_panel_checks import exercise_panel
from ci_stack import CLEANUP_TIMEOUT_S, check_robot_identity, exit_skipping_ros_teardown, log

ROBOT = "so_arm101_urdf"


def main() -> int:
    if lucyd_running():
        log("FAIL: Lucy already runs in this clone, stop it first")
        return 1
    try:
        start_lucy()
        lucyctl("start", f"lucy.mujoco@{ROBOT}", "--wait")
        ros = join_robot_graph(ROBOT)
        check_controllers(ros)
        check_robot_identity(ros, ROBOT)
        exercise_panel(ros, ROBOT)
        lucyctl("stop", f"lucy.mujoco@{ROBOT}", "--wait")
    except Exception as exc:
        log(f"FAIL: {exc}")
        print_unit_logs()
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        stop_lucy()
    log(f"PASS ({ROBOT} in MuJoCo)")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())

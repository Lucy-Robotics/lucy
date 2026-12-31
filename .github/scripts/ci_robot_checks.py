#!/usr/bin/env python3
"""Check one robot that lucyd runs. A process each: every robot has a ROS graph of its own."""

from __future__ import annotations

import faulthandler
import sys

from ci_graph_checks import (
    check_config_services,
    check_controllers,
    check_description_reaches_the_panel,
    check_meshes_resolve_locally,
    check_one_latched_description,
)
from ci_lucyd import join_robot_graph
from ci_panel_checks import exercise_panel
from ci_stack import CLEANUP_TIMEOUT_S, check_robot_identity, exit_skipping_ros_teardown, log


def main(robot: str) -> int:
    ros = join_robot_graph(robot)
    try:
        check_robot_identity(ros, robot)
        check_one_latched_description(ros)
        check_meshes_resolve_locally(ros.description)
        check_controllers(ros)
        check_config_services(ros)
        check_description_reaches_the_panel(robot)
        exercise_panel(ros, robot)
    except Exception as error:
        log(f"FAIL ({robot}): {error}")
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        ros.close()
    log(f"PASS ({robot})")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    exit_skipping_ros_teardown(main(sys.argv[1]))

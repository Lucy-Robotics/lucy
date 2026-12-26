#!/usr/bin/env bash
# Interactive Pixi shell with RoboStack + colcon overlay (for ros2 CLI debugging).
set -euo pipefail
ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"
cd "${ROOT}"
echo "Lucy dev shell — RoboStack + install/ overlay active."
echo ""
echo "  ros2 topic list          ros2 service list"
echo "  ros2 launch lucy_bringup lucy.launch.py rviz:=true"
echo ""
echo "  Or use pixi component tasks from another terminal:"
echo "    pixi run core | rviz | hardware"
echo "    pixi run control-panel | rqt | lucy-cli"
echo ""
echo "  Robot package (default: the installed one, so_arm101_urdf if several):"
echo "    LUCY_ROBOT_PACKAGE=thais_urdf pixi run core"
echo "  Gazebo: pixi run lucyctl -- start lucy.simulation@so_arm101_urdf"
echo "  Another robot on the network: pixi run core -- domain_id:=3"
echo "    then ROS_DOMAIN_ID=3 for ros2 / rqt in this shell"
echo ""
# shellcheck source=launcher/scripts/robot_ros_env.sh
source "${ROOT}/launcher/scripts/robot_ros_env.sh"
if [[ -n "${robot_env:-}" ]]; then
  echo "  Connected to the robot lucyd runs."
  # The ros2 daemon keeps the RMW it was started with.
  pixi run -q "$@" ros2 daemon stop >/dev/null 2>&1 || true
fi
exec pixi shell "$@"

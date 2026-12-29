#!/usr/bin/env bash
# Interactive Pixi shell with RoboStack + colcon overlay (for ros2 CLI debugging).
set -euo pipefail
ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"
cd "${ROOT}"
echo "Lucy dev shell — RoboStack + install/ overlay active."
echo ""
echo "  ros2 topic list          ros2 service list"
echo ""
echo "  From another terminal:"
echo "    pixi run lucyd"
echo "    pixi run lucyctl -- start lucy.emulator@so_arm101_urdf      # simulated robot"
echo "    pixi run lucyctl -- start lucy.simulation@so_arm101_urdf    # Gazebo"
echo "    pixi run lucyctl -- start ros_gui.rviz@so_arm101_urdf       # RViz"
echo "    pixi run rqt | lucy-cli"
echo ""
# shellcheck source=launcher/scripts/robot_ros_env.sh
source "${ROOT}/launcher/scripts/robot_ros_env.sh"
if [[ -n "${robot_env:-}" ]]; then
  echo "  Connected to the robot lucyd runs."
  # The ros2 daemon keeps the RMW it was started with.
  pixi run -q "$@" ros2 daemon stop >/dev/null 2>&1 || true
fi
exec pixi shell "$@"

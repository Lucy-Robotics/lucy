#!/usr/bin/env bash
# Run a GUI ROS tool inside Pixi with host GL env (Jetson / NixOS).
#
# Usage:
#   bash scripts/pixi_gui_launch.sh rqt
#   bash scripts/pixi_gui_launch.sh ros2 run lucy_cli tui

set -euo pipefail
ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"
# shellcheck source=scripts/nix_gl_env.sh
source "${ROOT}/launcher/scripts/nix_gl_env.sh"
# shellcheck source=launcher/scripts/robot_ros_env.sh
source "${ROOT}/launcher/scripts/robot_ros_env.sh"
cd "${ROOT}"
exec "$@"

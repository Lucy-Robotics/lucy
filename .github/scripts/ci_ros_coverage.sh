#!/usr/bin/env bash
set -euo pipefail

ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"
cd "$ROOT"

export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="$ROOT/.github/scripts${PYTHONPATH:+:$PYTHONPATH}"
export PYTEST_ADDOPTS="-p ci_skip_guard ${PYTEST_ADDOPTS:-}"

packages=(
  "supervisor modules/core/supervisor lucy_control_supervisor launch"
  "config_pipeline modules/core/config_pipeline lucy_config_pipeline launch"
  "config_generator modules/core/config_generator lucy_config_generator"
  "calibration modules/core/calibration lucy_calibration"
  "config_store modules/core/config_store lucy_config_store"
  "bringup modules/core/bringup launch"
  "gazebo modules/backends/gazebo lucy_gazebo"
  "video_stream modules/addons/video_stream/ros launch scripts"
  "teleop_leader modules/addons/teleop_leader/ros lucy_teleop"
  "so_arm101_urdf modules/robots/so_arm101_urdf launch scripts"
  "inmoov_urdf modules/robots/inmoov_urdf launch scripts"
  "inmoov_i2_urdf modules/robots/inmoov_i2_urdf launch"
  "teleop_gamepad modules/addons/teleop_gamepad/ros lucy_teleop_gamepad launch"
  "robocar_urdf modules/robots/robocar_urdf launch scripts"
  "marty_urdf modules/robots/marty_urdf launch"
  "reachy_mini_so101_humanoid_urdf modules/robots/reachy_mini_so101_humanoid_urdf launch"
  "unitree_r1_urdf modules/robots/unitree_r1_urdf launch"
  "unitree_g1_urdf modules/robots/unitree_g1_urdf launch"
  "zeroth_bridge_urdf modules/robots/zeroth_bridge_urdf launch"
  "navigation modules/addons/navigation/ros lucy_navigation"
  "oak_camera modules/addons/oak_camera/ros scripts"
  "device_camera modules/addons/device_camera/ros launch"
  "eye_leds modules/addons/eye_leds/ros lucy_eye_leds"
  "kinematics modules/addons/kinematics/ros lucy_kinematics"
  "hardware_discovery modules/addons/hardware_discovery/ros lucy_hardware_discovery"
  "ros_api modules/addons/ros_api/ros lucy_ros_api"
)

reports="$ROOT/build/coverage_reports"
mkdir -p "$reports"
export COVERAGE_FILE="$reports/.coverage"
status=0

for entry in "${packages[@]}"; do
  read -r name dir sources <<<"$entry"
  cov_args=()
  extra_args=()
  if [ "$name" = "bringup" ]; then
    extra_args+=(--ignore=modules/core/bringup/test/test_lucy_launch_paths.py)
  fi
  for source in $sources; do
    cov_args+=(--cov="$dir/$source")
  done
  python -m pytest "$dir/test" -p pytest_cov "${cov_args[@]}" ${extra_args[@]+"${extra_args[@]}"} --cov-branch \
    --cov-report="xml:$reports/$name.xml" --cov-report=term || status=1
done

exit "$status"

#!/usr/bin/env bash
set -euo pipefail

ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"
cd "$ROOT"

export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

packages=(
  "supervisor modules/core/supervisor lucy_control_supervisor launch"
  "config_pipeline modules/core/config_pipeline lucy_config_pipeline launch"
  "config_generator modules/core/config_generator lucy_config_generator"
  "calibration modules/core/calibration lucy_calibration"
  "bringup modules/core/bringup launch"
  "video_stream modules/addons/video_stream/ros launch scripts"
  "teleop_leader modules/addons/teleop_leader/ros lucy_teleop"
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

#!/usr/bin/env bash
set -euo pipefail

pixi run -e "$PIXI_ENV" panel-e2e-test so_arm101_urdf backend:=mujoco headless:=true

#!/usr/bin/env bash
# Gazebo server of one instance: sim.sh <run folder>.
# Pixi ships its own GL libraries: NixOS and Jetson need the host ones first.
set -e
# shellcheck source=launcher/scripts/nix_gl_env.sh
source "$(dirname "${BASH_SOURCE[0]}")/../../../../launcher/scripts/nix_gl_env.sh"
exec python -m lucy_gazebo.sim "$1"

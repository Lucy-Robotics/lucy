#!/usr/bin/env bash
set -euo pipefail

# A GPU-less Linux runner has no EGL vendor, so OGRE segfaults on the camera sensor without it.
if [ "$(uname)" = Linux ]; then
  sudo apt-get update -qq && sudo apt-get install -y libegl-mesa0 libgl1-mesa-dri
fi
pixi run -e "$PIXI_ENV" python .github/scripts/ci_gazebo_e2e_test.py

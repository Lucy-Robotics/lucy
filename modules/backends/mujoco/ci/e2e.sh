#!/usr/bin/env bash
set -euo pipefail

mkdir -p .lucy && touch .lucy/headless
pixi run -e "$PIXI_ENV" python .github/scripts/ci_mujoco_e2e_test.py

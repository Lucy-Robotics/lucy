#!/usr/bin/env bash
set -euo pipefail

pixi run -e "$PIXI_ENV" python .github/scripts/ci_robocar_e2e_test.py

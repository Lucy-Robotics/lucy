#!/usr/bin/env bash
# Gazebo window of one instance: window.sh <workspace>.
# None when Headless is ticked in lucy-tui, nor on a computer without a screen.
set -e
[[ ! -e "$1/.lucy/headless" ]] || exit 0
[[ "$(uname)" == Darwin || -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] || exit 0
# shellcheck source=launcher/scripts/nix_gl_env.sh
source "$(dirname "${BASH_SOURCE[0]}")/../../../../launcher/scripts/nix_gl_env.sh"
exec gz sim -g

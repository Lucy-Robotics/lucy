#!/usr/bin/env bash
# Start Lucy (ROS 2 Jazzy) via Pixi.
#
# Prerequisite: python3 install.py
#
# Usage:
#   ./launch_lucy.sh                lucyd (started in the background if not running) + the control
#                                   panel + a simulated arm + lucy-tui, the terminal interface
#                                   (without lucy-tui when there is no terminal)
#   ./launch_lucy.sh --tui          lucyd + lucy-tui, without starting the control panel
#   ./launch_lucy.sh --panel        lucyd + the control panel, then gives the terminal back
#   ./launch_lucy.sh --headless <cmd>  run a single command, e.g. ros2 doctor --report
#   ./launch_lucy.sh --shell          interactive pixi shell

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$SCRIPT_DIR"  # .env, install/, control_panel/
cd "$SCRIPT_DIR"

# Prefer user-local Pixi (official installer) over distro/nix packages.
export PATH="${HOME}/.pixi/bin:${PATH}"

PIXI_ENV="$(python3 "${SCRIPT_DIR}/installer/module_selection.py" env 2>/dev/null || echo full)"

if [ -f "$REPO_ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$REPO_ROOT/.env"
  set +a
fi

if ! command -v pixi &>/dev/null; then
  {
    echo "pixi not found (looked in ~/.pixi/bin and PATH)."
    echo "Run:  python3 install.py   which installs pixi, or install it by hand:"
    echo "      curl -fsSL https://pixi.sh/install.sh | PIXI_VERSION=0.86.0 bash"
  } >&2
  exit 1
fi

if [[ ! -f "$REPO_ROOT/install/setup.bash" && ! -f "$REPO_ROOT/install/setup.bat" ]]; then
  echo "Workspace not built. Run python3 install.py" >&2
  exit 1
fi

case "${1:-}" in
  --headless)
    shift
    if [ $# -eq 0 ]; then
      set -- ros2 doctor --report
    fi
    exec pixi run -e "$PIXI_ENV" -- "$@"
    ;;
  --shell)
    PIXI_ENVIRONMENT_NAME="$PIXI_ENV" exec bash "${SCRIPT_DIR}/launcher/scripts/pixi_dev_shell.sh" -e "$PIXI_ENV"
    ;;
  *) exec pixi run -e "$PIXI_ENV" python installer/lucy_start.py "$@" ;;
esac

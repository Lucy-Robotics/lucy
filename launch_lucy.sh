#!/usr/bin/env bash
# Start the Lucy stack (ROS 2 Jazzy) via Pixi.
#
# Prerequisite: python3 install.py
#
# Usage:
#   ./launch_lucy.sh                lucyd (started in the background if not running) + the control
#                                   panel + lucy-tui, the terminal interface (default; --panel
#                                   without a terminal)
#   ./launch_lucy.sh --tui          lucyd + lucy-tui, without starting the control panel
#   ./launch_lucy.sh --panel        lucyd + the control panel, then gives the terminal back
#   ./launch_lucy.sh --legacy       tmux + Control Center launcher (Python, being replaced; no backend:=hardware)
#                                   LUCY_LAUNCHER=legacy makes it the default (Lucy.py Launch, CI)
#   ./launch_lucy.sh --headless <cmd>  run a single command, e.g. ros2 doctor --report
#   ./launch_lucy.sh --shell          interactive pixi shell (ros2 launch hints)
#
# Dev mode (DEV=true in env or .env): drop into an interactive Jazzy shell with the control
# panel running in background; you launch the ROS stack yourself (handy commands are printed).
#
# Ports published on the host: lucy_api PORT_API (9180), control panel PORT_CONTROL_PANEL (defaults
# to VITE_PORT from control_panel/.env, else 4004). Vite proxies /api to lucy_api.
#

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

# Delegates to launcher/scripts/port_open.sh so this and the launcher readiness probes
# share one implementation. That also covers the case this used to miss:
# Debian-family bash is sometimes built without net redirections, where the
# /dev/tcp fallback fails exactly like a closed port, and every candidate port
# would look free.
host_port_in_use() {
  bash "${SCRIPT_DIR}/launcher/scripts/port_open.sh" "$1"
}

resolve_host_port() {
  local label="$1"
  local p="$2"
  local limit=$((p + 50))
  while [ "$p" -le "$limit" ]; do
    if ! host_port_in_use "$p"; then
      if [ "$p" != "$2" ]; then
        echo "Port $2 ($label) in use; using $p instead." >&2
      fi
      echo "$p"
      return 0
    fi
    p=$((p + 1))
  done
  echo "$2"
}

vite_listen_port_from_envfile() {
  local f="$REPO_ROOT/control_panel/.env"
  local raw val
  [[ -f "$f" ]] || return 1
  raw=$(grep -E '^[[:space:]]*VITE_PORT[[:space:]]*=' "$f" | tail -1 2>/dev/null || true)
  [[ -n "$raw" ]] || return 1
  val="${raw#*=}"
  val="${val#"${val%%[![:space:]]*}"}"
  val="${val%"${val##*[![:space:]]}"}"
  val="${val//\"/}"
  val="${val//\'/}"
  [[ "$val" =~ ^[0-9]+$ ]] || return 1
  echo "$val"
}

vite_scheme_from_envfile() {
  local f="$REPO_ROOT/control_panel/.env"
  local raw val
  [[ -f "$f" ]] || { echo "http"; return; }
  raw=$(grep -E '^[[:space:]]*VITE_HTTPS[[:space:]]*=' "$f" | tail -1 2>/dev/null || true)
  val="${raw#*=}"
  val="${val#"${val%%[![:space:]]*}"}"
  val="${val%"${val##*[![:space:]]}"}"
  val="${val//\"/}"
  val="${val//\'/}"
  if [[ "$(echo "$val" | tr '[:upper:]' '[:lower:]')" == "true" ]]; then
    echo "https"
  else
    echo "http"
  fi
}

if ! command -v pixi &>/dev/null; then
  {
    echo "pixi not found (looked in ~/.pixi/bin and PATH)."
    echo "Run:  python3 install.py   which installs pixi, or install it by hand:"
    echo "      curl -fsSL https://pixi.sh/install.sh | PIXI_VERSION=0.86.0 bash"
  } >&2
  exit 1
fi

if [[ ! -f "$REPO_ROOT/install/setup.bash" && ! -f "$REPO_ROOT/install/setup.bat" ]]; then
  echo "Workspace not built. Run python3 install.py or Install in Lucy.py" >&2
  exit 1
fi

lucyd_reachable() {
  local address
  address="$(cat "$REPO_ROOT/.lucy/run/lucyd.addr" 2>/dev/null)" || return 1
  host_port_in_use "${address##*:}"
}

# The first `pixi run lucyd` compiles it (cargo run --release): give it minutes.
LUCYD_START_TIMEOUT_S="${LUCYD_START_TIMEOUT_S:-900}"
# A target wanting control_panel.dev: stopping a robot from the panel leaves the panel up.
PANEL_UNIT="control_panel.session"

start_lucyd() {
  lucyd_reachable && return 0
  mkdir -p "$REPO_ROOT/.lucy"
  local port ws_port
  port="$(resolve_host_port lucyd 7420)"
  ws_port="$(resolve_host_port 'lucyd websocket' "$((port + 1))")"
  export LUCYD_LISTEN="${LUCYD_LISTEN:-127.0.0.1:$port}" LUCYD_WS_LISTEN="${LUCYD_WS_LISTEN:-127.0.0.1:$ws_port}"
  echo "Starting lucyd (log: .lucy/lucyd.log)"
  nohup pixi run -e "$PIXI_ENV" lucyd >"$REPO_ROOT/.lucy/lucyd.log" 2>&1 &
  local pid=$! waited=0
  until lucyd_reachable; do
    if ! kill -0 "$pid" 2>/dev/null || (( waited >= LUCYD_START_TIMEOUT_S )); then
      echo "lucyd did not start. Last lines of .lucy/lucyd.log:" >&2
      tail -n 20 "$REPO_ROOT/.lucy/lucyd.log" >&2
      return 1
    fi
    (( waited % 15 == 14 )) && echo "Waiting for lucyd (first start builds it)..."
    sleep 1
    waited=$((waited + 1))
  done
}

# A lucyd started before this unit existed must re-read the module.toml files.
start_panel() {
  pixi run -e "$PIXI_ENV" lucyctl -- start "$PANEL_UNIT" "$@" 2>/dev/null \
    || { pixi run -e "$PIXI_ENV" lucyctl -- reload \
         && pixi run -e "$PIXI_ENV" lucyctl -- start "$PANEL_UNIT" "$@"; }
}

prepare_tui() {
  local port scheme ip
  port="$(vite_listen_port_from_envfile || echo 4004)"
  scheme="$(vite_scheme_from_envfile)"
  export LUCY_PANEL_URL="${scheme}://localhost:${port}" LUCY_PANEL_NETWORK_URLS=""
  for ip in $(python3 "$SCRIPT_DIR/launcher/network_ips.py" 2>/dev/null); do
    LUCY_PANEL_NETWORK_URLS+="${scheme}://${ip}:${port} "
  done
  if host_port_in_use "$port"; then
    export LUCY_NO_OPEN=1
  fi
}

open_tui() {
  local rc=0
  pixi run -e "$PIXI_ENV" lucy-tui || rc=$?
  if lucyd_reachable; then
    echo "Lucy keeps running in the background: ./lucy opens it again, pixi run lucyctl -- shutdown stops it."
  fi
  exit "$rc"
}

if [[ $# -eq 0 ]]; then
  if [[ "${LUCY_LAUNCHER:-}" == legacy ]]; then
    set -- --legacy
  elif [[ ! -t 0 || ! -t 1 ]]; then
    set -- --panel
  fi
fi
case "${1:-}" in
  --legacy) shift ;;
  --headless|--shell) ;;
  --tui)
    start_lucyd
    prepare_tui
    open_tui
    ;;
  "")
    start_lucyd
    prepare_tui
    start_panel || true
    open_tui
    ;;
  *)
    start_lucyd
    # Robots are started from the panel's robot menu, not here.
    start_panel --wait
    panel_port="$(vite_listen_port_from_envfile || echo 4004)"
    echo
    echo "Lucy is running. Open the control panel and start a robot from its robot menu:"
    echo "  $(vite_scheme_from_envfile)://localhost:${panel_port}"
    echo "lucyd keeps running in the background. Stop everything with: pixi run lucyctl -- shutdown"
    exit 0
    ;;
esac

# Control Center instance (--legacy). A launcher already shown in a terminal belongs to
# someone: another ./launch_lucy.sh starts a second instance beside it instead of
# joining it, in tmux session lucy_ws_<n>, with API and control panel ports
# shifted by <n> and the next free ROS domain (picked by the launcher, see
# launcher/instance.py). A detached instance is re-attached. LUCY_TMUX_SESSION
# pins the session.
pick_tmux_session() {
  local n=0 s
  while (( n <= 100 )); do
    s="lucy_ws_${n}"
    # "=" asks tmux for this exact name: a bare lucy_ws_1 also matches lucy_ws_10.
    if ! tmux list-windows -t "=${s}" -F '#{window_name}' 2>/dev/null | grep -qx Lucy \
      || [[ "$(tmux display-message -p -t "=${s}:" '#{session_attached}' 2>/dev/null)" == 0 ]]; then
      echo "${s}"
      return
    fi
    n=$((n + 1))
  done
  echo "lucy_ws_${n}"
}

TMUX_SESSION="lucy_ws_0"
INSTANCE=0
case "${1:-}" in
  --headless|--shell) ;;
  *)
    if command -v tmux >/dev/null 2>&1; then
      TMUX_SESSION="${LUCY_TMUX_SESSION:-$(pick_tmux_session)}"
      [[ "${TMUX_SESSION}" =~ ^lucy_ws_([0-9]+)$ ]] && INSTANCE="${BASH_REMATCH[1]}"
    fi
    ;;
esac

PORT_CONTROL_PANEL_CONTAINER="${PORT_CONTROL_PANEL_CONTAINER:-}"
if [[ -z "$PORT_CONTROL_PANEL_CONTAINER" ]]; then
  if v="$(vite_listen_port_from_envfile)"; then
    PORT_CONTROL_PANEL_CONTAINER="$v"
  else
    PORT_CONTROL_PANEL_CONTAINER=4004
  fi
fi
PORT_CONTROL_PANEL="$(resolve_host_port 'control panel' "$(( ${PORT_CONTROL_PANEL:-$PORT_CONTROL_PANEL_CONTAINER} + INSTANCE ))")"
PORT_API="$(( ${PORT_API:-9180} + INSTANCE ))"
LCP_SCHEME="${LUCY_LCP_SCHEME:-$(vite_scheme_from_envfile)}"

export LUCY_LCP_PUBLISHED_HOST_PORT="$PORT_CONTROL_PANEL"
export LUCY_LCP_CONTAINER_PORT="$PORT_CONTROL_PANEL_CONTAINER"
export LUCY_LCP_SCHEME="$LCP_SCHEME"
export PORT_API

if (( INSTANCE > 0 )); then
  echo "Lucy instance ${INSTANCE}: tmux session ${TMUX_SESSION}, API port ${PORT_API}"
fi
echo "Control panel: ${LCP_SCHEME}://localhost:${PORT_CONTROL_PANEL}"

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
esac

# tmux runs on the host, outside the workspace env; the launcher runs in pixi run.
# install.py provides it with `pixi global install tmux` (in ~/.pixi/bin, on PATH
# above) when the system has none.
case "$(uname -s)" in
  Linux|Darwin)
    if command -v tmux >/dev/null 2>&1; then
      export LUCY_TMUX_SESSION="$TMUX_SESSION"
      # Passed on the command line: a session created on a running tmux server
      # starts from the server's environment, i.e. the first instance's.
      INSTANCE_ENV="LUCY_TMUX_SESSION=${TMUX_SESSION} PORT_API=${PORT_API}"
      INSTANCE_ENV+=" LUCY_LCP_PUBLISHED_HOST_PORT=${LUCY_LCP_PUBLISHED_HOST_PORT}"
      INSTANCE_ENV+=" LUCY_LCP_CONTAINER_PORT=${LUCY_LCP_CONTAINER_PORT} LUCY_LCP_SCHEME=${LUCY_LCP_SCHEME}"
      INSTANCE_ENV+=" LUCY_NO_OPEN=${LUCY_NO_OPEN:-}"
      INSTANCE_ENV+=" LUCY_TAKEN_DOMAINS=${LUCY_TAKEN_DOMAINS:-}"
      LAUNCH_CMD="cd \"${SCRIPT_DIR}\" && env ${INSTANCE_ENV} pixi run -e ${PIXI_ENV} -- python -m launcher"
      # Package windows keep the session alive after the Control Center exits, so
      # "session exists" does not imply "Lucy window exists".
      exec bash -c "
        set -e
        tmux start-server
        if ! tmux has-session -t '=${TMUX_SESSION}' 2>/dev/null; then
          tmux new-session -d -s ${TMUX_SESSION} -n Lucy \"${LAUNCH_CMD}\"
        elif ! tmux list-windows -t '=${TMUX_SESSION}' -F '#{window_name}' | grep -qx Lucy; then
          tmux new-window -t '=${TMUX_SESSION}:' -n Lucy \"${LAUNCH_CMD}\"
        fi
        bash \"${SCRIPT_DIR}/launcher/scripts/tmux_theme.sh\" '${TMUX_SESSION}' || true
        tmux select-window -t '=${TMUX_SESSION}:Lucy' 2>/dev/null || true
        tmux attach-session -t '=${TMUX_SESSION}'
      "
    fi
    {
      echo "tmux not found: the Lucy launcher needs it on Linux/macOS."
      echo "Install it with:  pixi global install tmux"
      echo "            (or:  python3 install.py, which offers to install it)"
      echo "Without tmux:     ./launch_lucy.sh --shell   or   --headless <cmd>"
    } >&2
    exit 1
    ;;
esac

# Git Bash / MSYS on Windows: no tmux — run the Control Center launcher directly.
exec pixi run -e "$PIXI_ENV" -- python -m launcher

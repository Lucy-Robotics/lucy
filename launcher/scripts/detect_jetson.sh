#!/usr/bin/env bash
# Bash helpers for Jetson detection. Logic lives in launcher/jetson.py.

_LUCY_WS_ROOT="$(d="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; until [[ -f "$d/pixi.toml" || "$d" == / ]]; do d="$(dirname "$d")"; done; printf %s "$d")"

_lucy_jetson_python() {
  if [[ -x "${_LUCY_WS_ROOT}/.pixi/envs/default/bin/python" ]]; then
    printf '%s\n' "${_LUCY_WS_ROOT}/.pixi/envs/default/bin/python"
  elif command -v python &>/dev/null; then
    command -v python
  else
    command -v python3
  fi
}

_lucy_jetson_py() {
  local py
  py="$(_lucy_jetson_python)"
  PYTHONPATH="${_LUCY_WS_ROOT}${PYTHONPATH:+:${PYTHONPATH}}" "${py}" "$@"
}

lucy_is_jetson() {
  _lucy_jetson_py -c "from launcher.jetson import is_jetson; import sys; sys.exit(0 if is_jetson() else 1)"
}

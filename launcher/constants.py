"""Paths, timeouts, and markers for the Lucy launcher."""

import os
from pathlib import Path

LAUNCHER_ROOT = Path(__file__).resolve().parent  # launcher/: config, scripts
REPO_ROOT = next(p for p in LAUNCHER_ROOT.parents if (p / "pixi.toml").is_file())  # pixi.toml, .pixi, install, .env, control_panel
CONFIG_DIR = LAUNCHER_ROOT / "config"
DEFAULT_CONFIG_FILE = CONFIG_DIR / "launcher_config.json"
LOCAL_CONFIG_FILE = CONFIG_DIR / "launcher_config.json.local"
INSTALLED_MODULES_FILE = REPO_ROOT / ".lucy" / "installed.json"
DEFAULT_TMUX_SESSION = "lucy_ws_0"
# One Control Center per tmux session. launch_lucy.sh starts the first one in
# lucy_ws_0 and the next in lucy_ws_<n> when the previous ones are in use: an
# instance with its own files, ROS domain and ports. Processes are tied to their
# instance by this variable.
TMUX_SESSION = os.environ.get("LUCY_TMUX_SESSION", DEFAULT_TMUX_SESSION)


def state_root(environ=os.environ) -> Path:
    """Lucy's state, outside the repo: $XDG_STATE_HOME/lucy (~/.local/state/lucy).

    Holds one directory per ws (tmux session) for its selection and modifiers,
    and every Control Center's pidfile: sessions, ports and ROS domains are
    host-wide, so each launcher must see the others' claims."""
    base = environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "lucy"


def pidfile_for(session: str, root: Path) -> Path:
    return root / f"launcher.{session}.pid"


STATE_ROOT = state_root()
STATE_DIR = STATE_ROOT / TMUX_SESSION
STATE_FILE = STATE_DIR / "modifiers.json"
SELECTION_FILE = STATE_DIR / "selection.json"
OPTIONS_FILE = STATE_DIR / "options.json"
LAUNCHER_PIDFILE = pidfile_for(TMUX_SESSION, STATE_ROOT)
# pgrep restricted to this instance's processes (readiness checks, teardown).
INSTANCE_PGREP = LAUNCHER_ROOT / "scripts" / "instance_pgrep.sh"
MIN_TERM_WIDTH = 40

LOADING_TIMEOUT = 30  # seconds before LOADING transitions to CRASHED
STOPPING_TIMEOUT = 30  # seconds to show STOPPING before giving up
REDRAW_INTERVAL_MS = 250  # TUI repaint tick while any package is live
IDLE_POLL_MS = 1000
ROS_LOG_RETENTION_DAYS = 7  # older ros2 launch log dirs are pruned on exit

LUCY_WS_MARKER = str(REPO_ROOT)


def _norm_path(s: str) -> str:
    return s.replace("\\", "/")


PIXI_ENV_MARKER = f"{_norm_path(LUCY_WS_MARKER)}/.pixi/"
CONTROL_PANEL_DIR = f"{_norm_path(LUCY_WS_MARKER)}/control_panel"
ORPHAN_CLEANUP_DEBOUNCE = 1.5

NIX_GL_ENV_SCRIPT = LAUNCHER_ROOT / "scripts" / "nix_gl_env.sh"
DDS_ENV_SCRIPT = LAUNCHER_ROOT / "scripts" / "dds_env.sh"

# Forward into tmux panes — GUI processes do not inherit the launcher session env.
GUI_ENV_KEYS = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "XAUTHORITY",
    "XDG_RUNTIME_DIR",
    "QT_QPA_PLATFORM",
    "QT_XCB_GL_INTEGRATION",
    "LIBGL_ALWAYS_SOFTWARE",
    "MESA_LOADER_DRIVER_OVERRIDE",
    "LIBGL_DRIVERS_PATH",
    "LD_LIBRARY_PATH",
    "LD_PRELOAD",
    "__EGL_VENDOR_LIBRARY_FILENAMES",
    "__GLX_VENDOR_LIBRARY_NAME",
    "GZ_IP",
    "LUCY_GPU_MODE",
    "LUCY_HEADLESS_RUNTIME_DIR",
    "GZ_RENDERING_PLUGIN_PATH",
    "GZ_RENDERING_RESOURCE_PATH",
)

# Files the launcher and the stack exchange, one set per instance.
INSTANCE_FILES = {
    "LUCY_STACK_STATUS_FILE": "lucy_stack_status",
    "LUCY_SELECT_ROBOT_FILE": "lucy_select_robot",
    "LUCY_SELECT_BACKEND_FILE": "lucy_select_backend",
    "LUCY_STOP_FILE": "lucy_stop",
}

# Also forwarded: the instance a pane belongs to and what is per instance.
# Windows start from the tmux server's environment, which is the first
# instance's, so a second instance must pass its own values explicitly.
INSTANCE_ENV_KEYS = (
    "LUCY_TMUX_SESSION",
    "ROS_DOMAIN_ID",
    "PORT_API",
    "LUCY_LCP_PUBLISHED_HOST_PORT",
    "LUCY_LCP_CONTAINER_PORT",
    "LUCY_LCP_SCHEME",
    "GZ_PARTITION",
    "LUCY_CONTROL_STATE_FILE",
    "LUCY_CLI_READY_FILE",
    *INSTANCE_FILES,
)

# Back-compat aliases used by tests and internal modules.
_PIXI_ENV_MARKER = PIXI_ENV_MARKER
_CONTROL_PANEL_DIR = CONTROL_PANEL_DIR
_ORPHAN_CLEANUP_DEBOUNCE = ORPHAN_CLEANUP_DEBOUNCE
_GUI_ENV_KEYS = GUI_ENV_KEYS

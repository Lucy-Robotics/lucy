"""Entry point for `python -m launcher`."""

import io
import traceback
import os
import shutil
import subprocess
import sys

try:
    import curses
except ImportError:
    curses = None

from .config import load_config, load_workspace_env
from .instance import export_instance_env
from .constants import STATE_DIR, STATE_FILE, TMUX_SESSION, LAUNCHER_ROOT, REPO_ROOT
from .apply import stop_all_packages
from .process import prune_ros_logs
from .shell import run_shell_command
from .state import LauncherState
from .preflight import (
    FORCE_STOP_ENV,
    claim_launcher_pidfile,
    guard_single_stack,
    leave_terminal,
    release_launcher_pidfile,
)
from .tmux import is_in_tmux, needs_tmux_session
from .tui import main


def run():
    if sys.platform == "win32":
        # The TUI starts, stops and polls every package through tmux, and Windows
        # has no equivalent, so run the workspace through Pixi directly instead.
        print(
            "The launcher TUI is not supported on Windows yet.\n"
            "\n"
            "Run the workspace with Pixi instead:\n"
            "  pixi run core            robot stack (Universal API on port 9180)\n"
            "  pixi run control-panel   web UI on http://localhost:4004\n"
            "  pixi run gazebo          stack with Gazebo\n"
            "  pixi run rviz            stack with RViz\n",
            file=sys.stderr,
        )
        sys.exit(1)
    if curses is None:
        print(
            "Error: launcher TUI requires curses (not available on this platform).",
            file=sys.stderr,
        )
        sys.exit(1)
    load_workspace_env()
    export_instance_env()
    if needs_tmux_session() and not is_in_tmux():
        print(
            f"Error: launcher must run inside the {TMUX_SESSION} tmux session (./launch_lucy.sh).",
            file=sys.stderr,
        )
        sys.exit(1)
    # Readiness checks in launcher_config.json run `bash scripts/...` from here.
    os.chdir(LAUNCHER_ROOT)

    # Before curses takes the terminal, so the question is readable and
    # answerable on a plain prompt.
    report = io.StringIO()
    if not guard_single_stack(out=report):
        leave_terminal(report.getvalue().strip())
        sys.exit(1)
    print(report.getvalue(), end="", file=sys.stderr)

    claim_launcher_pidfile()
    status, state = None, None
    try:
        status, state = curses.wrapper(main)
    except KeyboardInterrupt:
        curses.endwin()
        print("\nStopping all processes and exiting workspace...")
        status = "ExitWorkspace"
        try:
            state = LauncherState(load_config())
        except Exception:
            state = None
    except Exception:
        curses.endwin()
        release_launcher_pidfile()
        report_crash(traceback.format_exc())
        sys.exit(1)

    release_launcher_pidfile()

    if status == "RestartWorkspace":
        print("\nRestarting Lucy to load the modules you changed...")
        stop_all_packages(state)
        restart()

    if status == "ExitWorkspace":
        print("\nStopping all processes and exiting workspace...")
        stop_all_packages(state)
        if STATE_FILE.is_file():
            STATE_FILE.unlink()
        pruned = prune_ros_logs()
        if pruned:
            print(f"Pruned {pruned} ros2 log entries older than a week.")
        if needs_tmux_session():
            print("Terminating tmux session...")
            run_shell_command(f"tmux kill-session -t {TMUX_SESSION} 2>/dev/null")


CRASH_LOG = STATE_DIR / "launcher_crash.log"


def report_crash(trace):
    """Keep the traceback on screen and in a file: the tmux window closes when the launcher exits."""
    try:
        CRASH_LOG.parent.mkdir(parents=True, exist_ok=True)
        CRASH_LOG.write_text(trace, encoding="utf-8")
    except OSError:
        pass
    print(f"{trace}\nThe launcher crashed. Saved to {CRASH_LOG}", file=sys.stderr)
    if sys.stdin.isatty():
        try:
            input("Press Enter to close. ")
        except (EOFError, KeyboardInterrupt):
            pass


def restart():
    os.chdir(REPO_ROOT)
    env = subprocess.run(
        [sys.executable, str(REPO_ROOT / "installer" / "module_selection.py"), "env"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip() or "full"
    pixi = shutil.which("pixi") or os.path.expanduser("~/.pixi/bin/pixi")
    os.environ.update({"LUCY_NO_OPEN": "1", FORCE_STOP_ENV: "1"})
    os.execv(pixi, [pixi, "run", "-e", env, "--", "python", "-m", "launcher", *sys.argv[1:]])


if __name__ == "__main__":
    run()

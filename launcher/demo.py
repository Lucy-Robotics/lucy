"""The SO-ARM101 on the emulator with the Control Panel, until Ctrl+C (`lucy demo`).

lucy_cli.py runs it with the Pixi environment's Python and LUCY_TMUX_SESSION=lucy_demo,
so it is one more instance (see instance.py): own state, own claimed ROS domain, and a
cleanup that only matches its own processes.
"""

import http.client
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from .config import load_workspace_env
from .constants import REPO_ROOT, STATE_DIR
from .instance import claim_domains, export_instance_env, other_instance_claims
from .links import LinkRow, open_link
from .preflight import describe_running_stack, release_launcher_pidfile
from .process import (
    _in_lucy_workspace,
    _iter_processes,
    _matches_orphan_signature,
    cleanup_lucy_orphan_processes,
)

ROBOT = "so_arm101_urdf"
READY_TIMEOUT_S = 600  # the first start on macOS takes minutes (installer/macos/warm_up.py)
STOP_TIMEOUT_S = 20
LOG_TAIL_LINES = 15


class DemoError(Exception):
    pass


def port_open(port):
    return subprocess.call(["bash", "launcher/scripts/port_open.sh", str(port)], cwd=REPO_ROOT) == 0


def refuse_if_busy(ports):
    claims = other_instance_claims()
    if claims:
        sessions = sorted({s for owners in claims.values() for s in owners})
        raise DemoError(f"a Control Center is already open ({', '.join(sessions)}): use it, or close it first")
    stack = [(pid, cmd) for pid, cmd in _iter_processes()
             if _matches_orphan_signature(cmd) and _in_lucy_workspace(cmd, pid)]
    if stack:
        raise DemoError(f"{describe_running_stack(stack, [])}\nStop it first.")
    for name, port in ports.items():
        if port_open(port):
            raise DemoError(f"port {port} ({name}) is already in use: stop what uses it first")


def commands(pixi_env, panel_port):
    pixi_run = ["pixi", "run", "-e", pixi_env]
    return {
        "robot": [*pixi_run, "core", "backend:=emulator"],
        "panel": [*pixi_run, "panel-prod", "--port", str(panel_port), "--strictPort"],
    }


def start(name, command, env):
    with open(STATE_DIR / f"{name}.log", "wb") as log:
        return subprocess.Popen(command, cwd=REPO_ROOT, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def panel_answers(port):
    connection = http.client.HTTPConnection("localhost", port, timeout=2)
    try:
        connection.request("GET", "/")
        return connection.getresponse().status == 200
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def wait_until(ready, processes, timeout_s=READY_TIMEOUT_S):
    deadline = time.monotonic() + timeout_s
    while not ready():
        for name, process in processes.items():
            if process.poll() is not None:
                log = STATE_DIR / f"{name}.log"
                tail = log.read_text(errors="replace").splitlines()[-LOG_TAIL_LINES:]
                raise DemoError("\n".join([f"the {name} stopped:", *tail, f"Full log: {log}"]))
        if time.monotonic() > deadline:
            raise DemoError(f"not ready after {timeout_s}s, see the logs in {STATE_DIR}")
        time.sleep(0.5)


def _signal_group(process, sig):
    """False once every process of the group is gone."""
    process.poll()
    try:
        os.killpg(process.pid, sig)
    except (ProcessLookupError, PermissionError):  # macOS: EPERM when only zombies are left
        return False
    return True


def stop(processes, timeout_s=STOP_TIMEOUT_S):
    for process in processes:
        _signal_group(process, signal.SIGINT)
    deadline = time.monotonic() + timeout_s
    while any([_signal_group(p, 0) for p in processes]) and time.monotonic() < deadline:
        time.sleep(0.2)
    for process in processes:
        _signal_group(process, signal.SIGKILL)
        process.wait()


def open_panel(url):
    if os.environ.get("SSH_CONNECTION"):
        return f"Open in a browser: {url}"
    return open_link(LinkRow("Control Panel", url))


def run(pixi_env):
    load_workspace_env()
    panel_port = int(os.environ.get("PORT_CONTROL_PANEL") or 4004)
    rosbridge_port = int(os.environ.get("PORT_ROSBRIDGE") or 9090)
    refuse_if_busy({"Control Panel": panel_port, "rosbridge": rosbridge_port})

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ready_file = STATE_DIR / "control_ready"
    ready_file.unlink(missing_ok=True)
    export_instance_env()
    env = {
        **os.environ,
        "LUCY_ROBOT_PACKAGE": ROBOT,
        "LUCY_CONTROL_READY_FILE": str(ready_file),
        "PORT_ROSBRIDGE": str(rosbridge_port),
        "VITE_HTTPS": "false",
    }
    claim_domains({int(os.environ.get("ROS_DOMAIN_ID") or 0)})

    print("Starting the SO-ARM101 on the emulator (no robot needed) and the Control Panel.\n"
          "The first start can take a few minutes...", flush=True)
    processes = {}
    try:
        for name, command in commands(pixi_env, panel_port).items():
            processes[name] = start(name, command, env)
        wait_until(lambda: ready_file.is_file() and port_open(rosbridge_port) and panel_answers(panel_port), processes)
        print(open_panel(f"http://localhost:{panel_port}"))
        print('Click "Take control", then move a slider. Ctrl+C here stops everything.', flush=True)
        wait_until(lambda: False, processes, timeout_s=float("inf"))
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        print("\nStopping the demo...", flush=True)
        stop(processes.values())
        cleanup_lucy_orphan_processes()
        release_launcher_pidfile()


def _interrupt(signum, _frame):
    if signum == signal.SIGHUP:  # the terminal is gone: printing would fail and skip the cleanup
        sys.stdout = sys.stderr = open(os.devnull, "w")
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, _interrupt)
    signal.signal(signal.SIGHUP, _interrupt)
    try:
        run(Path(sys.prefix).name)
    except DemoError as exc:
        print(f"lucy demo: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

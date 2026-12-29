"""Start an installed Lucy: lucyd, the Control Panel and a robot, then the TUI when there is a terminal."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import panel_build
import running_lucy
import user_modules

RUNNING = running_lucy.ADDRESS
ROBOTS = RUNNING.with_name("instances.json")  # the running robots, written by lucyd
PANEL_PORT = RUNNING.with_name("panel.port")  # so a later start opens the panel where this one put it
LAST_ROBOT = RUNNING.parents[1] / "tui.json"  # the TUI starts it again, or says how when it is a real one
LOG = RUNNING.parents[1] / "lucyd.log"
START_PANEL = ["lucyctl", "start", "control_panel.session", "--wait"]
START_ROBOT = ["lucyctl", "start", "lucy.emulator@so_arm101_urdf"]
PORT = int(os.environ.get("PORT_CONTROL_PANEL") or 4004)
TIMEOUT_S = 30
# lucyd takes free ports, on this machine only, and writes them down: a clone can run its own beside this one.
FREE_PORTS = {"LUCYD_LISTEN": "127.0.0.1:0", "LUCYD_WS_LISTEN": "127.0.0.1:0"}


def panel_answers(port: int = PORT) -> bool:
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", port)) == 0


def panel_port() -> int:
    """Where the Lucy that runs put its panel."""
    return int(PANEL_PORT.read_text() or PORT) if PANEL_PORT.is_file() else PORT  # empty while it is written


def port_is_taken() -> bool:
    with socket.socket() as panel:
        if os.name != "nt":
            panel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            panel.bind(("0.0.0.0", PORT))
        except OSError:
            return True
    return panel_answers()


def start_panel() -> bool:
    try:
        return RUNNING.is_file() and subprocess.run(START_PANEL, capture_output=True, timeout=TIMEOUT_S).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def has_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def robot_runs() -> bool:
    return ROBOTS.is_file() and bool(json.loads(ROBOTS.read_bytes()))


def wait_for(ready, daemon=None) -> bool:
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline and (daemon is None or daemon.poll() is None):
        if ready():
            return True
        time.sleep(0.2)
    return False


def network_urls(port: int) -> str:
    script = Path(os.environ["LUCY_ROOT"], "network_ips.py")
    found = subprocess.run([sys.executable, script], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return " ".join(f"http://{ip}:{port}" for ip in found.stdout.split())


def start_robot(has_tui: bool) -> None:
    if not robot_runs() and not (has_tui and LAST_ROBOT.is_file()):
        subprocess.run(START_ROBOT, stdout=subprocess.DEVNULL)


def open_lucy(port: int, has_tui: bool) -> None:
    url = f"http://localhost:{port}"
    print(f"\nLucy is running: {url}", flush=True)
    if has_tui:
        subprocess.run(["lucy-tui"], env={**os.environ, "LUCY_PANEL_URL": url,
                                           "LUCY_PANEL_NETWORK_URLS": network_urls(port)})


def main() -> int:
    # lucy dev builds and shows a panel of its own, in this terminal.
    dev = "--dev" in sys.argv
    has_tui = has_terminal() and not dev
    user_modules.load()
    if not dev:
        panel_build.build()
    if start_panel():
        port = panel_port()
        if wait_for(lambda: panel_answers(port)):
            running_lucy.reload()
            if not dev:
                start_robot(has_tui)
                open_lucy(port, has_tui)
            return 0
    if port_is_taken():
        print(f"Port {PORT} is already used, by another Lucy or another program. Stop it, or start this one with "
              f"another port: PORT_CONTROL_PANEL={PORT + 1} ROS_DOMAIN_ID=1", file=sys.stderr)
        return 1
    if os.name == "nt":
        # Windows would load an older Visual C++ runtime of the system before the one of Lucy.
        subprocess.run([sys.executable, Path(os.environ["LUCY_ROOT"], "windows_vc_runtime.py")])
    log = LOG.open("w") if has_tui else None  # its lines would cover the TUI
    # D in the TUI leaves lucyd running: on Windows, closing this terminal would stop it.
    own_console = subprocess.CREATE_NO_WINDOW if os.name == "nt" and has_tui else 0
    PANEL_PORT.unlink(missing_ok=True)  # The port of the last Lucy, which lucy dev would open.
    daemon = subprocess.Popen(["lucyd", "run"], env={"LUCYD_LOG": "warn", **os.environ, **FREE_PORTS},
                              start_new_session=True, stdout=log, stderr=log, creationflags=own_console)
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    if wait_for(start_panel, daemon) and wait_for(panel_answers, daemon):
        PANEL_PORT.write_text(str(PORT))
        start_robot(has_tui)
        if dev:
            return daemon.wait()
        open_lucy(PORT, has_tui)
        if has_tui:
            try:
                daemon.wait(timeout=1)  # Q in the TUI stopped lucyd, D left it running
            except subprocess.TimeoutExpired:
                print("Lucy and its robot keep running in the background. To stop them: lucy, then Q.")
            return 0
        print("Ctrl-C stops Lucy and its robot.", flush=True)
        return daemon.wait()
    if daemon.poll() is None:
        print("The Control Panel did not start.", file=sys.stderr)
        if RUNNING.is_file():
            subprocess.run(["lucyctl", "shutdown"])
        else:
            daemon.terminate()
    daemon.wait()
    if log:
        print(LOG.read_text(errors="replace"), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

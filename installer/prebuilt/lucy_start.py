"""Start an installed Lucy: lucyd, the Control Panel and a simulated robot."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

RUNNING = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run", "lucyd.addr")
ROBOTS = RUNNING.with_name("instances.json")  # the running robots, written by lucyd
PANEL_PORT = RUNNING.with_name("panel.port")  # so a later start opens the panel where this one put it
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


def start_robot() -> None:
    subprocess.run(START_ROBOT, stdout=subprocess.DEVNULL)


def wait_for(ready, daemon=None) -> bool:
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline and (daemon is None or daemon.poll() is None):
        if ready():
            return True
        time.sleep(0.2)
    return False


def has_browser() -> bool:
    """Without a display, Linux would open a text browser in this terminal."""
    return sys.platform != "linux" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def show_panel(port: int) -> None:
    url = f"http://localhost:{port}"
    print(f"\nLucy is running: {url}", flush=True)
    if sys.stdout.isatty() and not os.environ.get("LUCY_NO_OPEN") and has_browser():
        webbrowser.open(url)


def main() -> int:
    os.environ.pop("LUCYD_ADDR", None)  # lucyctl would start the robot in another lucyd
    if start_panel():
        port = int(PANEL_PORT.read_text()) if PANEL_PORT.is_file() else PORT
        if wait_for(lambda: panel_answers(port)):
            if not ROBOTS.is_file() or not json.loads(ROBOTS.read_bytes()):
                start_robot()  # "Stop Lucy" in the panel stopped it and left lucyd running
            show_panel(port)
            return 0
    if port_is_taken():
        print(f"Port {PORT} is already used, by another Lucy or another program. Stop it, or start this one with "
              f"another port: PORT_CONTROL_PANEL={PORT + 1} ROS_DOMAIN_ID=1", file=sys.stderr)
        return 1
    if os.name == "nt":
        # Windows would load an older Visual C++ runtime of the system before the one of Lucy.
        subprocess.run([sys.executable, Path(os.environ["LUCY_ROOT"], "windows_vc_runtime.py")])
    daemon = subprocess.Popen(["lucyd", "run"], env={"LUCYD_LOG": "warn", **os.environ, **FREE_PORTS},
                              start_new_session=True)
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    if wait_for(start_panel, daemon) and wait_for(panel_answers, daemon):
        PANEL_PORT.write_text(str(PORT))
        start_robot()
        show_panel(PORT)
        print("Ctrl-C stops Lucy and its robot.", flush=True)
        return daemon.wait()
    if daemon.poll() is None:
        print("The Control Panel did not start.", file=sys.stderr)
        if RUNNING.is_file():
            subprocess.run(["lucyctl", "shutdown"])
        else:
            daemon.terminate()
    daemon.wait()
    return 1


if __name__ == "__main__":
    sys.exit(main())

"""Start an installed Lucy: lucyd, the Control Panel and a simulated robot."""

import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

RUNNING = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run", "lucyd.addr")
START_PANEL = ["lucyctl", "start", "control_panel.session", "--wait"]
START_ROBOT = ["lucyctl", "start", "lucy.emulator@so_arm101_urdf"]
PORT = int(os.environ.get("PORT_CONTROL_PANEL") or 4004)
URL = f"http://localhost:{PORT}"
TIMEOUT_S = 30
# lucyd takes free ports and writes them down, so a clone can run its own beside this one.
FREE_PORTS = {"LUCYD_LISTEN": "127.0.0.1:0", "LUCYD_WS_LISTEN": "127.0.0.1:0"}


def panel_answers() -> bool:
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", PORT)) == 0


def start_panel() -> bool:
    return RUNNING.is_file() and subprocess.run(START_PANEL, capture_output=True).returncode == 0


def wait_for(ready, daemon=None) -> bool:
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline and (daemon is None or daemon.poll() is None):
        if ready():
            return True
        time.sleep(0.2)
    return False


def show_panel() -> None:
    print(f"\nLucy is running: {URL}", flush=True)
    if sys.stdout.isatty() and not os.environ.get("LUCY_NO_OPEN"):
        webbrowser.open(URL)


def main() -> int:
    if start_panel() and wait_for(panel_answers):
        show_panel()
        return 0
    if panel_answers():
        print(f"Port {PORT} is already used, by another Lucy or another program. Stop it, or start this one with "
              f"another port: PORT_CONTROL_PANEL={PORT + 1}", file=sys.stderr)
        return 1
    daemon = subprocess.Popen(["lucyd", "run"], env={**FREE_PORTS, "LUCYD_LOG": "warn", **os.environ},
                              start_new_session=True)
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    if wait_for(start_panel, daemon) and wait_for(panel_answers, daemon):
        subprocess.run(START_ROBOT, stdout=subprocess.DEVNULL)
        show_panel()
        print("Ctrl-C stops Lucy and its robot.", flush=True)
        return daemon.wait()
    if daemon.poll() is None:
        print("The Control Panel did not start.", file=sys.stderr)
        subprocess.run(["lucyctl", "shutdown"])
    daemon.wait()
    return 1


if __name__ == "__main__":
    sys.exit(main())

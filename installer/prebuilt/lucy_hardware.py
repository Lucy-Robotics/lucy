"""Start the SO-101 of an installed Lucy through lucyd, which runs until it is stopped."""

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROBOT = "so_arm101_urdf"
START = ["lucyctl", "start", f"lucy.hardware@{ROBOT}", "--arg", ROBOT]
ATTEMPTS = 20
RUNNING = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run", "lucyd.addr")
FREE_PORTS = {"LUCYD_LISTEN": "127.0.0.1:0", "LUCYD_WS_LISTEN": "127.0.0.1:0"}
PORT = int(os.environ.get("PORT_CONTROL_PANEL") or 4004)
USB_ACCESS = Path(os.environ["LUCY_ROOT"], "modules/backends/hardware/scripts/firmware_usb_access.py")


def usb_is_blocked() -> bool:
    check = subprocess.run([sys.executable, USB_ACCESS, "--check"], stdout=subprocess.PIPE, text=True)
    if check.returncode != 1 or not check.stdout.strip():
        return False
    print(f"Lucy found your robot on {check.stdout.strip()}, but Linux blocks its USB port.\n"
          "Allow it once, then start again:\n\n    lucy allow-usb\n", file=sys.stderr)
    return True


def panel_port_is_taken() -> bool:
    with socket.socket() as connection, socket.socket() as panel:
        connection.settimeout(1)
        if os.name != "nt":
            panel.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            panel.bind(("0.0.0.0", PORT))
            if connection.connect_ex(("127.0.0.1", PORT)) != 0:
                return False
        except OSError:
            pass
    print(f"Port {PORT} is already used, by another Lucy or another program. Stop it, or start this one with "
          f"another port: PORT_CONTROL_PANEL={PORT + 1} PORT_API=9181 ROS_DOMAIN_ID=1", file=sys.stderr)
    return True


def arm_already_runs() -> bool:
    if not RUNNING.is_file() or subprocess.run(["lucyctl", "status"], capture_output=True).returncode != 0:
        return False
    print("This Lucy already runs the arm, from another terminal. Stop it there first.", file=sys.stderr)
    return True


def main() -> int:
    if sys.argv[1:] == ["--check-port"]:
        return int(panel_port_is_taken())
    os.environ.pop("LUCYD_ADDR", None)  # lucyctl would send the robot to another lucyd
    if arm_already_runs() or usb_is_blocked() or panel_port_is_taken():
        return 1
    daemon = subprocess.Popen(["lucyd", "run"], env={**os.environ, **FREE_PORTS}, start_new_session=True)
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    for _ in range(ATTEMPTS):
        if daemon.poll() is not None or (RUNNING.is_file() and subprocess.run(START).returncode == 0):
            return daemon.wait()
        time.sleep(0.5)
    if RUNNING.is_file():
        subprocess.run(["lucyctl", "shutdown"])
    else:
        daemon.terminate()
    daemon.wait()
    return 1


if __name__ == "__main__":
    sys.exit(main())

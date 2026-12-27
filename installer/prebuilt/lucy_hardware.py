"""Start the SO-101 of an installed Lucy through lucyd, which runs until it is stopped."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROBOT = "so_arm101_urdf"
START = ["lucyctl", "start", f"lucy.hardware@{ROBOT}", "--arg", ROBOT]
ATTEMPTS = 20
RUNNING = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run", "lucyd.addr")
# lucyd takes free ports and writes them down: on the usual ones, the arm could start in the lucyd of another Lucy.
FREE_PORTS = {"LUCYD_LISTEN": "127.0.0.1:0", "LUCYD_WS_LISTEN": "127.0.0.1:0"}
USB_ACCESS = Path(os.environ["LUCY_ROOT"], "modules/backends/hardware/scripts/firmware_usb_access.py")


def usb_is_blocked() -> bool:
    check = subprocess.run([sys.executable, USB_ACCESS, "--check"], stdout=subprocess.PIPE, text=True)
    if check.returncode != 1 or not check.stdout.strip():
        return False
    print(f"Lucy found your robot on {check.stdout.strip()}, but Linux blocks its USB port.\n"
          "Allow it once, then start again:\n\n    lucy allow-usb\n", file=sys.stderr)
    return True


def main() -> int:
    if usb_is_blocked():
        return 1
    daemon = subprocess.Popen(["lucyd", "run"], env={**os.environ, **FREE_PORTS})
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    for _ in range(ATTEMPTS):
        if daemon.poll() is not None or (RUNNING.is_file() and subprocess.run(START).returncode == 0):
            return daemon.wait()
        time.sleep(0.5)
    subprocess.run(["lucyctl", "shutdown"])
    daemon.wait()
    return 1


if __name__ == "__main__":
    sys.exit(main())

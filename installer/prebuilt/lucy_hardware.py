"""Start the SO-101 of an installed Lucy through lucyd, which runs until it is stopped."""

import os
import signal
import subprocess
import sys
import time

ROBOT = "so_arm101_urdf"
START = ["lucyctl", "start", f"lucy.hardware@{ROBOT}", "--arg", ROBOT]
ATTEMPTS = 20


def main() -> int:
    daemon = subprocess.Popen(["lucyd", "run"])
    # Windows sends Ctrl-C to lucyd too, and terminate() there would leave the robot's programs running.
    stop = (lambda *_: None) if os.name == "nt" else (lambda *_: daemon.terminate())
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    for _ in range(ATTEMPTS):
        if daemon.poll() is not None or subprocess.run(START).returncode == 0:
            return daemon.wait()
        time.sleep(0.5)
    subprocess.run(["lucyctl", "shutdown"])
    daemon.wait()
    return 1


if __name__ == "__main__":
    sys.exit(main())

"""Start Lucy once with its simulated arm, then stop it. macOS checks each new program the first time it runs, which
takes a while: better during the install than when the user first starts Lucy."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    with socket.socket() as probe, tempfile.TemporaryDirectory() as settings:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        # Another Lucy may run: this one stays away from its port, its topics and the settings of its robots.
        os.environ |= {"PORT_CONTROL_PANEL": str(port), "ROS_DOMAIN_ID": "101", "LUCY_CACHE_DIR": settings, "LUCY_DATA_DIR": settings}
        import lucy_start
        import running_lucy
        import module_selection
        from prebuilt import module_packages

        # What was added starts with the robot, and may open a camera or a USB device: only the user starts it.
        if running_lucy.answers() or set(module_selection.load() or []) - set(module_packages.in_lucy(module_packages.of_lucy(module_selection.catalog()))):
            return 0
        print("Starting Lucy once, so that macOS checks it now and not at your first start...", flush=True)
        try:
            if lucy_start.start():
                running_lucy.lucyctl("start", running_lucy.SIMULATED + lucy_start.SIMULATED_ARM, "--wait",
                                     stdout=subprocess.DEVNULL, timeout=lucy_start.TIMEOUT_S)
        except subprocess.TimeoutExpired:
            pass  # The first start of the user does the rest.
        finally:
            if running_lucy.answers():
                running_lucy.main("stop")
            lucy_start.PANEL_PORT.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

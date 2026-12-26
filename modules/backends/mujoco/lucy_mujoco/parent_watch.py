# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import os
import threading
import time

POLL_S = 0.5


def stop_with_parent(stop: threading.Event) -> None:
    # A SIGKILLed supervisor cannot stop its bridges, and macOS has no parent-death signal.
    parent = os.getppid()

    def watch() -> None:
        while os.getppid() == parent:
            time.sleep(POLL_S)
        stop.set()

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()

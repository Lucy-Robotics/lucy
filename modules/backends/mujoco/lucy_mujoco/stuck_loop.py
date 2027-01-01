# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import faulthandler
import os
import threading
import time

STUCK_S = 30


def end_process_when_stuck(loop_turned: threading.Event) -> None:
    loop_turned.wait()
    quiet_s = 0
    while quiet_s < STUCK_S:
        loop_turned.clear()
        time.sleep(1)
        quiet_s = 0 if loop_turned.is_set() else quiet_s + 1
    faulthandler.dump_traceback()
    os._exit(1)

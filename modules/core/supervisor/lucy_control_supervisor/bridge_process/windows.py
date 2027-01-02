# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import signal
import subprocess


def popen_kwargs() -> dict:
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}


def request_stop(popen: subprocess.Popen) -> None:
    # terminate() is TerminateProcess here, which would skip the bridge's torque release.
    popen.send_signal(signal.CTRL_BREAK_EVENT)

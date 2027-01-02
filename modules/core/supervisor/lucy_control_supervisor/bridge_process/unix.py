# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import subprocess
import sys

from lucy_control_supervisor.node_exec import die_with_parent


def popen_kwargs() -> dict:
    return {
        "start_new_session": True,
        "preexec_fn": die_with_parent if sys.platform == "linux" else None,
    }


def request_stop(popen: subprocess.Popen) -> None:
    popen.terminate()

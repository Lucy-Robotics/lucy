# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import sys

if sys.platform == "win32":
    from lucy_control_supervisor.bridge_process.windows import (
        popen_kwargs,
        request_stop,
    )
else:
    from lucy_control_supervisor.bridge_process.unix import popen_kwargs, request_stop

__all__ = ["popen_kwargs", "request_stop"]

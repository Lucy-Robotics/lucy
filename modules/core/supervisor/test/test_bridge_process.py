# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import signal
import subprocess
import sys

from lucy_control_supervisor.bridge_process import unix
from lucy_control_supervisor.bridge_process import windows
import pytest
from runner_fakes import FakePopen


def test_windows_bridge_gets_its_own_group_and_ctrl_break_to_drop_torque(monkeypatch):
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    monkeypatch.setattr(signal, "CTRL_BREAK_EVENT", 1, raising=False)
    bridge = FakePopen()
    windows.request_stop(bridge)
    assert windows.popen_kwargs() == {"creationflags": 0x200}
    assert bridge.calls == ["signal 1"]


def test_unix_bridge_gets_its_own_session_and_sigterm():
    bridge = FakePopen()
    unix.request_stop(bridge)
    assert unix.popen_kwargs()["start_new_session"] is True
    assert bridge.calls == ["terminate"]


CATCHES_CTRL_BREAK = """
import signal, sys, time
signal.signal(signal.SIGBREAK, lambda *_: sys.exit(7))
print("ready", flush=True)
while True:
    time.sleep(0.05)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console groups")
def test_windows_ctrl_break_reaches_only_the_bridge_stop_handler():
    child = subprocess.Popen(
        [sys.executable, "-c", CATCHES_CTRL_BREAK],
        stdout=subprocess.PIPE,
        text=True,
        **windows.popen_kwargs(),
    )
    assert child.stdout.readline().strip() == "ready"
    windows.request_stop(child)
    assert child.wait(timeout=10) == 7

# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import os
import subprocess
import sys
import time

import pytest

CHILD = """
import pathlib, sys, threading
from lucy_mujoco.parent_watch import stop_with_parent
stop = threading.Event()
stop_with_parent(stop)
pathlib.Path(sys.argv[1], "started").touch()
if stop.wait(20):
    pathlib.Path(sys.argv[1], "stopped").touch()
"""
PARENT = """
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", sys.argv[1], sys.argv[2]], start_new_session=True)
time.sleep(60)
"""


def wait_for(path, seconds):
    deadline = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    return path.exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows stops it with the job object")
def test_the_simulator_stops_when_its_supervisor_is_killed(tmp_path):
    parent = subprocess.Popen([sys.executable, "-c", PARENT, CHILD, str(tmp_path)])
    try:
        assert wait_for(tmp_path / "started", 10)
        time.sleep(1)
        assert not (tmp_path / "stopped").exists()
    finally:
        parent.kill()
        parent.wait()
    assert wait_for(tmp_path / "stopped", 5)

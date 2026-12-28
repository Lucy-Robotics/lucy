import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(sys.platform == "win32", reason="bash scripts do not run on Windows")
@pytest.mark.parametrize("args", [[], ["--panel"], ["--tui"]])
def test_the_script_starts_lucy_as_the_lucy_command_does(tmp_path, args):
    repo, pixi = tmp_path / "repo", tmp_path / ".pixi/bin/pixi"
    (repo / "install").mkdir(parents=True)
    (repo / "install/setup.bash").touch()
    shutil.copy(REPO / "launch_lucy.sh", repo)
    pixi.parent.mkdir(parents=True)
    pixi.write_text('#!/bin/sh\necho "$*"\nexit 3\n')
    pixi.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "LUCY_LAUNCHER"} | {"HOME": str(tmp_path)}
    done = subprocess.run(["bash", str(repo / "launch_lucy.sh"), *args], env=env, capture_output=True, text=True, timeout=30)
    assert (done.returncode, done.stdout.split()) == (3, ["run", "-e", "full", "python", "installer/lucy_start.py", *args])

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "pixi_install.py"
PIXI = f"""#!{sys.executable}
import json, pathlib, sys, time
if sys.argv[1] == "list":
    if pathlib.Path("offline").exists():
        sys.exit("no internet")
    print(json.dumps([dict(name=name, version="1", build="0", kind="conda") for name in ("here", "a", "b")]))
    sys.exit()
for name in ("a", "b"):
    time.sleep(0.8)
    pathlib.Path(".pixi/envs/full/conda-meta", name + "-1-0.json").touch()
sys.exit(3)
"""


@pytest.fixture
def install(tmp_path):
    pixi = tmp_path / "bin" / "pixi"
    pixi.parent.mkdir()
    pixi.write_text(PIXI)
    pixi.chmod(0o755)
    records = tmp_path / ".pixi/envs/full/conda-meta"
    records.mkdir(parents=True)
    (records / "here-1-0.json").touch()
    env = {**os.environ, "PATH": f"{pixi.parent}{os.pathsep}{os.environ['PATH']}"}
    return lambda: subprocess.run([sys.executable, SCRIPT, "-e", "full"], cwd=tmp_path, env=env, capture_output=True, text=True)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-in for pixi")
def test_each_package_that_was_missing_is_counted_once_it_is_in_place(install):
    done = install()
    assert done.stdout.splitlines() == ["[0/2] packages to install", "[1/2] a-1-0", "[2/2] b-1-0"]
    assert done.returncode == 3


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-in for pixi")
def test_an_install_goes_on_without_a_count_when_pixi_cannot_list_the_packages(install, tmp_path):
    (tmp_path / "offline").touch()
    done = install()
    assert done.stdout == "" and done.returncode == 3

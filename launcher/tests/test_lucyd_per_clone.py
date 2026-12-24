import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FAKE_PIXI = f"""#!{sys.executable}
import os, pathlib, socket, sys
if sys.argv[-1] == "lucyd":
    host, port = os.environ.get("LUCYD_LISTEN", "127.0.0.1:7420").split(":")
    with socket.create_server((host, int(port))) as server:
        run = pathlib.Path(".lucy/run")
        run.mkdir(parents=True)
        (run / "lucyd.addr").write_text(f"{{host}}:{{port}}")
        server.settimeout(20)
        try:
            while not pathlib.Path("done").exists():
                server.accept()[0].close()
        except TimeoutError:
            pass
"""


@pytest.fixture
def other_clone_lucyd():
    server = socket.socket()
    try:
        server.bind(("127.0.0.1", 7420))
        server.listen()
    except OSError:
        pass
    yield
    server.close()


@pytest.mark.skipif(sys.platform == "win32", reason="bash scripts do not run on Windows")
def test_a_clone_starts_its_own_lucyd_beside_the_one_of_another_clone(tmp_path, other_clone_lucyd):
    clone, home = tmp_path / "clone", tmp_path / "home"
    (clone / "install").mkdir(parents=True)
    (clone / "install" / "setup.bash").touch()
    (clone / "launcher" / "scripts").mkdir(parents=True)
    shutil.copy(REPO / "launch_lucy.sh", clone)
    shutil.copy(REPO / "launcher" / "scripts" / "port_open.sh", clone / "launcher" / "scripts")
    pixi = home / ".pixi" / "bin" / "pixi"
    pixi.parent.mkdir(parents=True)
    pixi.write_text(FAKE_PIXI)
    pixi.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LUCY", "PIXI"))}
    result = subprocess.run(["bash", str(clone / "launch_lucy.sh")], env={**env, "HOME": str(home)},
                            capture_output=True, text=True, timeout=30)
    (clone / "done").touch()
    assert result.returncode == 0, result.stderr
    port = int((clone / ".lucy" / "run" / "lucyd.addr").read_text().split(":")[1])
    socket.create_connection(("127.0.0.1", port), timeout=2).close()
    assert port != 7420

import os
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PANEL = "run -e full lucyctl -- start control_panel.session"
TUI = "run -e full lucy-tui"

pty = pytest.importorskip("pty", reason="bash scripts do not run on Windows")


@pytest.fixture
def launch(tmp_path):
    repo, home, calls = tmp_path / "repo", tmp_path / "home", tmp_path / "calls"
    for name in ("launch_lucy.sh", "launcher/scripts/port_open.sh"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, repo / name)
    for name in ("install/setup.bash", ".lucy/run/lucyd.addr"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).touch()
    pixi = home / ".pixi/bin/pixi"
    pixi.parent.mkdir(parents=True)
    ips, urls = repo / "launcher/network_ips.py", tmp_path / "urls"
    ips.write_text('print("10.0.0.5 100.85.90.5")')
    pixi.write_text(f'#!/bin/sh\necho "$LUCY_PANEL_NETWORK_URLS" > "{urls}"\necho "$*" >> "{calls}"\ncase "$*" in *"$FAIL"*) exit 3;; esac\n')
    pixi.chmod(0o755)

    def run(*args, terminal=True, fail="none"):
        calls.write_text("")
        with socket.create_server(("127.0.0.1", 0)) as lucyd:
            port = lucyd.getsockname()[1]
            (repo / ".lucy/run/lucyd.addr").write_text(f"127.0.0.1:{port}")
            env = {k: v for k, v in os.environ.items() if k != "LUCY_LAUNCHER"}
            env |= {"HOME": str(home), "FAIL": fail}
            master, slave = pty.openpty()
            tty = slave if terminal else subprocess.DEVNULL
            done = subprocess.run(["bash", str(repo / "launch_lucy.sh"), *args], env=env,
                                  stdin=tty, stdout=tty, stderr=tty, timeout=30)
            os.close(slave)
            os.close(master)
        return done.returncode, calls.read_text().splitlines()

    run.ips, run.urls = ips, urls
    return run


def test_a_terminal_gets_the_panel_and_lucy_tui(launch):
    assert launch() == (0, [PANEL, TUI])


def test_a_panel_that_does_not_start_still_opens_lucy_tui(launch):
    _, calls = launch(fail="lucyctl")
    assert calls[-1] == TUI


def test_without_a_terminal_only_the_panel_starts(launch):
    assert launch(terminal=False) == (0, [f"{PANEL} --wait"])


def test_panel_gives_the_terminal_back(launch):
    assert launch("--panel") == (0, [f"{PANEL} --wait"])


def test_tui_does_not_start_the_panel(launch):
    assert launch("--tui") == (0, [TUI])


def test_the_exit_code_of_lucy_tui_is_kept(launch):
    assert launch(fail="lucy-tui") == (3, [PANEL, TUI])


def test_lucy_tui_gets_the_panel_url_of_each_network_address(launch):
    launch("--tui")
    assert launch.urls.read_text().split() == ["http://10.0.0.5:4004", "http://100.85.90.5:4004"]


def test_lucy_tui_opens_without_the_network_addresses(launch):
    launch.ips.unlink()
    assert launch("--tui") == (0, [TUI])
    assert launch.urls.read_text().split() == []

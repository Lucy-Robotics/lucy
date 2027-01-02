from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from ci_stack import PANEL_PORT, ROOT, CheckFailed, Ros, log, port_open

RUN = ROOT / ".lucy" / "run"
START_TIMEOUT_S = 180.0
MOVE_TIMEOUT_S = 20.0


def wait_for(what: str, ok, timeout_s: float = MOVE_TIMEOUT_S) -> None:
    deadline = time.time() + timeout_s
    while not ok():
        if time.time() > deadline:
            raise CheckFailed(f"never saw {what}")
        time.sleep(0.1)


def zenoh_client(instance: str) -> Path:
    return RUN / instance / "zenoh_client.json"


def join_robot_graph(instance: str) -> Ros:
    os.environ["RMW_IMPLEMENTATION"] = "rmw_zenoh_cpp"
    os.environ["ZENOH_SESSION_CONFIG_URI"] = str(zenoh_client(instance))
    return Ros()


def lucyd_running() -> bool:
    address = RUN / "lucyd.addr"
    return address.is_file() and port_open(int(address.read_text().rsplit(":", 1)[1]))


def lucyctl(*args: str, check: bool = True) -> None:
    command = ["pixi", "run", "-e", os.environ["PIXI_ENVIRONMENT_NAME"], "lucyctl", "--", *args]
    log(" ".join(command[4:]))
    subprocess.run(command, cwd=ROOT, check=check)


def start_lucy() -> None:
    subprocess.run(["bash", "launch_lucy.sh", "--panel"], cwd=ROOT, check=True)
    wait_for("the control panel", lambda: port_open(PANEL_PORT), START_TIMEOUT_S)


def stop_lucy() -> None:
    if lucyd_running():
        lucyctl("shutdown", check=False)


def print_unit_logs() -> None:
    for path in sorted((RUN / "logs").glob("*.log")):
        lines = path.read_text(errors="replace").splitlines()[-30:]
        print(f"[{path.name}]", *lines, sep="\n", flush=True)

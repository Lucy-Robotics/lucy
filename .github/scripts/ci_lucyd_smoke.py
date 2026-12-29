#!/usr/bin/env python3

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from ci_stack import PANEL_PORT, ROOT, CheckFailed, Ros, exit_skipping_ros_teardown, log, path_outside, port_open

sys.path.insert(0, str(ROOT / "modules/core/config_pipeline/lucy_config_pipeline/ros"))
sys.path.insert(0, str(ROOT / "launcher/scripts"))
from lucyd_client import LucydClient, LucydError  # noqa: E402
from orphan_nodes import windows_processes  # noqa: E402

RUNTIME = ROOT / ".lucy" / "run"
START_TIMEOUT_S = 120.0
BRINGUP_TIMEOUT_S = float(os.environ.get("LUCY_CI_BRINGUP_TIMEOUT", "300"))
SHUTDOWN_TIMEOUT_S = 90.0
EXIT_TIMEOUT_S = 15.0
EXPECTED_UNITS = (
    "lucy.emulator@{0}", "emulator.control@{0}", "emulator.controllers@{0}", "core.rsp@{0}",
    "core.zenohd@{0}", "core.api@{0}", "core.config@{0}", "control_panel.dev",
)
Process = tuple[int, int, str]


def processes() -> list[Process]:
    if os.name == "nt":
        return windows_processes()
    table = subprocess.run(["ps", "-eo", "pid=,ppid=,args="], capture_output=True, text=True, check=True)
    rows = (line.split(None, 2) for line in table.stdout.splitlines())
    return [(int(row[0]), int(row[1]), row[2]) for row in rows if len(row) == 3]


def leftovers(before: list[Process], after: list[Process], workspace: str) -> list[Process]:
    known = {pid for pid, _, _ in before}
    root = workspace.replace("\\", "/").lower()
    return [
        process for process in after
        if process[0] not in known and root in process[2].replace("\\", "/").lower()
    ]


def not_ready(units: list[dict], expected: list[str]) -> dict[str, str]:
    found = {unit["name"]: unit for unit in units}
    waiting = {}
    for name in expected:
        unit = found.get(name)
        state = unit["state"] if unit else "unknown"
        job = unit.get("job") if unit else None
        if state != "active" or job:
            waiting[name] = f"{state}, {job} pending" if job else state
    return waiting


def start_lucyd() -> subprocess.Popen:
    environment = os.environ.get("PIXI_ENVIRONMENT_NAME", "full")
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(
        f"pixi run -e {environment} lucyd".split(), cwd=ROOT, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        env={**os.environ, "PATH": path_outside(ROOT, os.environ["PATH"])}, **options,
    )
    threading.Thread(target=echo, args=(process,), daemon=True).start()
    return process


def echo(process: subprocess.Popen) -> None:
    for line in process.stdout:
        print(line, end="", flush=True)


def connect(process: subprocess.Popen) -> LucydClient:
    deadline = time.time() + START_TIMEOUT_S
    while time.time() < deadline:
        if process.poll() is not None:
            raise CheckFailed(f"lucyd exited with {process.returncode}")
        try:
            return LucydClient.from_address_file(RUNTIME / "lucyd.addr", timeout=SHUTDOWN_TIMEOUT_S)
        except LucydError:
            time.sleep(0.5)
    raise CheckFailed(f"lucyd does not answer after {START_TIMEOUT_S:.0f}s")


def wait_for_units(client: LucydClient, robot: str) -> None:
    expected = [name.format(robot) for name in EXPECTED_UNITS]
    deadline = time.time() + BRINGUP_TIMEOUT_S
    while True:
        waiting = not_ready(client.list_units(), expected)
        panel = port_open(PANEL_PORT)
        if not waiting and panel:
            log(f"{len(expected)} units active, panel on {PANEL_PORT}")
            return
        if time.time() > deadline:
            raise CheckFailed(f"units not active: {waiting}, panel port open: {panel}")
        time.sleep(1.0)


def check_ros_graph(robot: str) -> None:
    os.environ["RMW_IMPLEMENTATION"] = "rmw_zenoh_cpp"
    os.environ["ZENOH_SESSION_CONFIG_URI"] = (RUNTIME / robot / "zenoh_client.json").as_posix()
    ros = Ros()
    try:
        joints = ros.wait_for("any joint", bool, timeout_s=60.0)
        log(f"/joint_states carries {len(joints)} joints")
        deadline = time.time() + 60.0
        while not any(name.startswith("/config/") for name, _ in ros.node.get_service_names_and_types()):
            if time.time() > deadline:
                raise CheckFailed("the config pipeline serves no /config/ service")
            time.sleep(1.0)
        log("the config pipeline serves /config/")
    finally:
        ros.close()


def shut_down(client: LucydClient, process: subprocess.Popen) -> None:
    started = time.time()
    client.request({"cmd": "shutdown"})
    log(f"every unit stopped in {time.time() - started:.1f}s")
    try:
        code = process.wait(timeout=EXIT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise CheckFailed("lucyd still runs after shutdown") from None
    if code != 0:
        raise CheckFailed(f"lucyd exited with {code}")


def check_nothing_left(before: list[Process]) -> None:
    deadline = time.time() + EXIT_TIMEOUT_S
    while left := leftovers(before, processes(), str(ROOT)):
        if time.time() > deadline:
            raise CheckFailed(f"processes left after shutdown: {left}")
        time.sleep(1.0)
    log("no process left")


def dump_unit_logs() -> None:
    for path in sorted((RUNTIME / "logs").glob("*.log")):
        tail = path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        print(f"--- {path.name}", *tail, sep="\n", flush=True)


def kill(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()


def main() -> int:
    robot = sys.argv[1] if len(sys.argv) > 1 else "so_arm101_urdf"
    sys.stdout.reconfigure(errors="replace")
    before = processes()
    process = start_lucyd()
    try:
        client = connect(process)
        client.start(f"lucy.emulator@{robot}", [robot])
        wait_for_units(client, robot)
        check_ros_graph(robot)
        wait_for_units(client, robot)
        shut_down(client, process)
        check_nothing_left(before)
    except Exception as error:
        log(f"FAIL: {error}")
        dump_unit_logs()
        return 1
    finally:
        kill(process)
    log(f"PASS ({robot})")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())

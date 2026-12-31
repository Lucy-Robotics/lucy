#!/usr/bin/env python3
"""Run each emulated robot under lucyd, drive it from the panel, then check that nothing is left."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time

from ci_lucyd import RUN, print_unit_logs, wait_for
from ci_stack import PANEL_PORT, ROOT, CheckFailed, log, path_outside, port_open

sys.path.insert(0, str(ROOT / "modules/core/config_pipeline/lucy_config_pipeline/ros"))
sys.path.insert(0, str(ROOT / "launcher/scripts"))
from lucyd_client import LucydClient, LucydError  # noqa: E402
from orphan_nodes import windows_processes  # noqa: E402

BACKEND = "emulator"
START_TIMEOUT_S = 120.0
BRINGUP_TIMEOUT_S = float(os.environ.get("LUCY_CI_BRINGUP_TIMEOUT", "300"))
SHUTDOWN_TIMEOUT_S = 90.0
EXIT_TIMEOUT_S = 15.0
ROBOT_CHECKS_TIMEOUT_S = 900.0
RESTART_TIMEOUT_S = 30.0
EXPECTED_UNITS = (
    f"lucy.{BACKEND}@{{0}}", f"{BACKEND}.control@{{0}}", f"{BACKEND}.controllers@{{0}}", "core.rsp@{0}",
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
            return LucydClient.from_address_file(RUN / "lucyd.addr", timeout=SHUTDOWN_TIMEOUT_S)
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


def check_robot(robot: str) -> None:
    script = ROOT / ".github" / "scripts" / "ci_robot_checks.py"
    if subprocess.run([sys.executable, str(script), robot], cwd=ROOT, timeout=ROBOT_CHECKS_TIMEOUT_S).returncode:
        raise CheckFailed(f"the checks of {robot} failed")


def still_up(units: list[dict], robot: str) -> list[str]:
    return [unit["name"] for unit in units
            if unit["name"].endswith(f"@{robot}") and (unit["state"] not in ("inactive", "failed") or unit.get("job"))]


def stop_robot(client: LucydClient, robot: str) -> None:
    client.stop(f"lucy.{BACKEND}@{robot}")
    wait_for(f"every unit of {robot} stopped", lambda: not still_up(client.list_units(), robot), SHUTDOWN_TIMEOUT_S)
    log(f"every unit of {robot} stopped")


def api_processes(table: list[Process]) -> set[int]:
    root = str(ROOT).replace("\\", "/").lower()
    commands = ((pid, command.replace("\\", "/").lower().strip('"')) for pid, _, command in table)
    return {pid for pid, command in commands if command.startswith(f"{root}/install/") and "/lucy-api" in command}


def check_api_restarts_after_a_crash(client: LucydClient, robot: str) -> None:
    crashed = api_processes(processes())
    if not crashed:
        raise CheckFailed("no lucy_api process to kill")
    for pid in crashed:
        os.kill(pid, signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
    wait_for("lucy_api started again after a crash", lambda: api_processes(processes()) - crashed, RESTART_TIMEOUT_S)
    wait_for_units(client, robot)
    log("lucyd started lucy_api again after a crash")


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


def kill(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()


def main(robots: list[str]) -> int:
    before = processes()
    process = start_lucyd()
    try:
        client = connect(process)
        for previous, robot in zip([None, *robots], robots):
            if previous:
                stop_robot(client, previous)
            client.start(f"lucy.{BACKEND}@{robot}", [robot])
            wait_for_units(client, robot)
            check_robot(robot)
            wait_for_units(client, robot)
        check_api_restarts_after_a_crash(client, robots[-1])
        shut_down(client, process)
        check_nothing_left(before)
    except Exception as error:
        log(f"FAIL: {error}")
        print_unit_logs()
        return 1
    finally:
        kill(process)
    log(f"PASS ({', '.join(robots)})")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:] or ["so_arm101_urdf"]))

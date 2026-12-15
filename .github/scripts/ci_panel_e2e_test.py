#!/usr/bin/env python3

from __future__ import annotations

import faulthandler
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

from ci_panel_checks import exercise_panel
from ci_panel_faults import exercise_faults
from ci_ros_contract import check_ros_contract
from ci_stack import (
    CLEANUP_TIMEOUT_S,
    PANEL_PORT,
    ROOT,
    ROSBRIDGE_PORT,
    CheckFailed,
    Ros,
    check_robot_identity,
    exit_skipping_ros_teardown,
    log,
    path_outside,
    port_open,
)

BRINGUP_TIMEOUT_S = float(os.environ.get("LUCY_CI_BRINGUP_TIMEOUT", "300"))
DISCOVERY_S = 3.0
PREVIOUS_STACK_TIMEOUT_S = 30.0
DIED = "process has died"
deaths: list[str] = []


def start(pixi_args: str) -> subprocess.Popen:
    pixi_args = f"-e {os.environ.get('PIXI_ENVIRONMENT_NAME', 'full')} {pixi_args}"
    output = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True, "errors": "replace"}
    if os.name == "nt":
        proc = subprocess.Popen(
            f'cmd.exe /d /s /c "pixi run {pixi_args}"', cwd=ROOT,
            env={**os.environ, "PATH": path_outside(ROOT, os.environ["PATH"])},
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, **output,
        )
    else:
        proc = subprocess.Popen(
            [shutil.which("pixi"), "run", *pixi_args.split()], cwd=ROOT, start_new_session=True, **output
        )
    threading.Thread(target=echo, args=(proc,), daemon=True).start()
    return proc


def echo(proc: subprocess.Popen) -> None:
    for line in proc.stdout:
        print(line, end="", flush=True)
        if DIED in line:
            deaths.append(line.strip())


def fail_on_death() -> None:
    if deaths:
        raise CheckFailed(f"a stack process died: {deaths[0]}")


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        proc.send_signal(signal.CTRL_BREAK_EVENT)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        return
    os.killpg(proc.pid, signal.SIGINT)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)


def wait_for_port(port: int, procs: dict[str, subprocess.Popen]) -> None:
    deadline = time.time() + BRINGUP_TIMEOUT_S
    while not port_open(port):
        fail_on_death()
        if any(p.poll() is not None for p in procs.values()) or time.time() > deadline:
            raise CheckFailed(f"port {port} never opened")
        time.sleep(1.0)


def wait_for_stack(ros: Ros, procs: dict[str, subprocess.Popen]) -> None:
    deadline = time.time() + BRINGUP_TIMEOUT_S
    while time.time() < deadline:
        dead = [name for name, p in procs.items() if p.poll() is not None]
        if dead:
            raise CheckFailed(f"exited before the stack came up: {dead}")
        fail_on_death()
        if port_open(ROSBRIDGE_PORT) and port_open(PANEL_PORT) and ros.snapshot():
            log("rosbridge, panel and /joint_states are up")
            return
        time.sleep(2.0)
    raise CheckFailed(
        f"stack not up within {BRINGUP_TIMEOUT_S:.0f}s (rosbridge={port_open(ROSBRIDGE_PORT)}, "
        f"panel={port_open(PANEL_PORT)}, joint_states={bool(ros.snapshot())})"
    )


def wait_for_previous_stack(ros: Ros) -> None:
    time.sleep(DISCOVERY_S)
    deadline = time.time() + PREVIOUS_STACK_TIMEOUT_S
    while (left := ros.stack_nodes()) and time.time() < deadline:
        time.sleep(1.0)
    if left:
        raise CheckFailed(f"a previous stack is still running: {sorted(left)}")


def main() -> int:
    robot = sys.argv[1] if len(sys.argv) > 1 else "inmoov_urdf"
    launch_args = " ".join([f"robot_package:={robot}", *sys.argv[2:]])
    ros = Ros()
    procs: dict[str, subprocess.Popen] = {}
    try:
        wait_for_previous_stack(ros)
        procs = {"core": start(f"core {launch_args}")}
        wait_for_port(ROSBRIDGE_PORT, procs)
        procs["control-panel"] = start("control-panel")
        log(f"started pixi run core {launch_args}, then pixi run control-panel")
        wait_for_stack(ros, procs)
        check_robot_identity(ros, robot)
        check_ros_contract(ros)
        exercise_panel(ros, robot)
        exercise_faults(ros)
    except Exception as exc:
        log(f"FAIL: {exc}")
        return 1
    finally:
        faulthandler.dump_traceback_later(CLEANUP_TIMEOUT_S, exit=True)
        ros.close()
        for proc in procs.values():
            stop(proc)
    log(f"PASS ({robot})")
    return 0


if __name__ == "__main__":
    exit_skipping_ros_teardown(main())

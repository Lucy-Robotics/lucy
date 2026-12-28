"""Tell the Lucy that runs, if any, that its modules changed, or to stop.

    running_lucy.py reload              it reads its modules again
    running_lucy.py reload --restart    and its simulated robot starts again with them
    running_lucy.py stop                it stops, with its robot
    running_lucy.py state               prints running or stopped
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time

import place

RUN = place.ROOT / ".lucy" / "run"
ADDRESS = RUN / "lucyd.addr"
SIMULATED = "lucy.emulator@"
os.environ.pop("LUCYD_ADDR", None)  # lucyctl would talk to another lucyd
restarted: dict[str, bool] = {}  # the simulated robots restarted last, and whether lucyd accepted to start them


def lucyctl(*command: str, **options) -> subprocess.CompletedProcess:
    return subprocess.run([*place.program("lucyctl"), *command], cwd=place.ROOT, **options)


def answers() -> bool:
    """A lucyd that died leaves its address behind."""
    try:
        host, port = ADDRESS.read_text(encoding="utf-8").strip().rsplit(":", 1)
        socket.create_connection((host.strip("[]"), int(port)), timeout=1).close()
    except (OSError, ValueError):
        return False
    return True


def reload() -> bool:
    if not answers():
        return False
    if lucyctl("reload").returncode == 0:
        return True
    print("lucy: the running Lucy could not reload its modules, quit it and run lucy again", file=sys.stderr)
    return False


def check() -> bool:
    """Say which modules lucyd leaves out, or which units it cannot start: else only its log does."""
    checked = subprocess.run([*place.program("lucyd"), "check"], cwd=place.ROOT, capture_output=True, text=True)
    if checked.returncode:
        print(checked.stdout or checked.stderr, end="", file=sys.stderr, flush=True)
    return checked.returncode == 0


def robots() -> list[dict]:
    """The running robots, which lucyd writes down."""
    running = RUN / "instances.json"
    return json.loads(running.read_text(encoding="utf-8")) if running.is_file() else []


def has_failed(unit: str) -> bool:
    """Not stopped by the user, which leaves it inactive."""
    return lucyctl("get", unit, capture_output=True, text=True).stdout.split()[2:3] == ["failed"]


def broken_robots(units: list[str]) -> list[str]:
    """The robots that the last change broke, unless the user started another one since."""
    if any(unit.startswith("lucy.") and unit not in restarted for unit in units):
        return []
    return [robot for robot, accepted in restarted.items()
            if robot not in units and (not accepted or has_failed(robot))]


def stop(robot: str) -> None:
    """Also waits for its programs: lucyd starts one that is still stopping with its old manifest."""
    lucyctl("stop", robot, "--wait")
    while b" deactivating" in lucyctl("tree", robot, capture_output=True).stdout:
        time.sleep(0.05)


def restart_simulated_robot() -> None:
    """So that it runs with the change. A real robot is left alone: it could move."""
    units = [unit["name"] for robot in robots() for unit in robot["units"]]
    simulated = [unit for unit in units if unit.startswith(SIMULATED)] + broken_robots(units)
    if simulated:
        restarted.clear()
    for unit in simulated:
        print(f"Restarting {unit.removeprefix(SIMULATED)} with your changes.", flush=True)
        # lucyctl restart leaves out a program that was not there when the robot started.
        stop(unit)
        restarted[unit] = lucyctl("start", unit).returncode == 0
    if units and not simulated:
        print("Your changes apply the next time you start the robot.", flush=True)


def main(command: str, *options: str) -> int:
    if command == "stop":
        if answers():
            return lucyctl("shutdown").returncode
        print("Lucy is not running.")
    elif command == "state":
        print("running" if answers() else "stopped")
    elif reload():
        if check():
            print("The running Lucy now follows this change.", flush=True)
        if "--restart" in options:
            restart_simulated_robot()
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

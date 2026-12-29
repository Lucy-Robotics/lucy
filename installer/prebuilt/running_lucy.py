"""Tell the Lucy that runs, if any, that the modules of the user changed."""

import json
import os
import subprocess
import time
from pathlib import Path

RUN = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run")
ADDRESS = RUN / "lucyd.addr"
SIMULATED = "lucy.emulator@"
os.environ.pop("LUCYD_ADDR", None)  # lucyctl would talk to another lucyd
restarted: dict[str, bool] = {}  # the simulated robots restarted last, and whether lucyd accepted to start them


def reload() -> bool:
    return ADDRESS.is_file() and subprocess.run(["lucyctl", "reload"]).returncode == 0


def has_failed(unit: str) -> bool:
    """Not stopped by the user, which leaves it inactive."""
    shown = subprocess.run(["lucyctl", "get", unit], capture_output=True, text=True).stdout.split()
    return shown[2:3] == ["failed"]


def broken_robots(units: list[str]) -> list[str]:
    """The robots that the last change broke, unless the user started another one since."""
    if any(unit.startswith("lucy.") and unit not in restarted for unit in units):
        return []
    return [robot for robot, accepted in restarted.items()
            if robot not in units and (not accepted or has_failed(robot))]


def stop(robot: str) -> None:
    """Also waits for its programs: lucyd starts one that is still stopping with its old manifest."""
    subprocess.run(["lucyctl", "stop", robot, "--wait"])
    while b" deactivating" in subprocess.run(["lucyctl", "tree", robot], capture_output=True).stdout:
        time.sleep(0.05)


def restart_simulated_robot() -> None:
    """So that it runs with the change. A real robot is left alone: it could move."""
    robots = json.loads((RUN / "instances.json").read_text(encoding="utf-8"))
    units = [unit["name"] for robot in robots for unit in robot["units"]]
    simulated = [unit for unit in units if unit.startswith(SIMULATED)] + broken_robots(units)
    if simulated:
        restarted.clear()
    for unit in simulated:
        print(f"Restarting {unit.removeprefix(SIMULATED)} with your changes.", flush=True)
        # lucyctl restart leaves out a program that was not there when the robot started.
        stop(unit)
        restarted[unit] = subprocess.run(["lucyctl", "start", unit]).returncode == 0
    if units and not simulated:
        print("Your changes apply the next time you start the robot.", flush=True)

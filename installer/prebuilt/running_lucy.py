"""Tell the Lucy that runs, if any, that the modules of the user changed."""

import json
import os
import subprocess
from pathlib import Path

RUN = Path(os.environ["LUCY_WORKSPACE"], ".lucy", "run")
ADDRESS = RUN / "lucyd.addr"
SIMULATED = "lucy.emulator@"
os.environ.pop("LUCYD_ADDR", None)  # lucyctl would talk to another lucyd


def reload() -> bool:
    return ADDRESS.is_file() and subprocess.run(["lucyctl", "reload"]).returncode == 0


def restart_simulated_robot() -> None:
    """So that it runs with the change. A real robot is left alone: it could move."""
    robots = json.loads((RUN / "instances.json").read_text(encoding="utf-8"))
    units = [unit["name"] for robot in robots for unit in robot["units"]]
    simulated = [unit for unit in units if unit.startswith(SIMULATED)]
    for unit in simulated:
        print(f"Restarting {unit.removeprefix(SIMULATED)} with your changes.", flush=True)
        # lucyctl restart leaves out a program that was not there when the robot started.
        subprocess.run(["lucyctl", "stop", unit, "--wait"])
        subprocess.run(["lucyctl", "start", unit])
    if units and not simulated:
        print("Your changes apply the next time you start the robot.", flush=True)

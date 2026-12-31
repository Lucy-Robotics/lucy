from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import lucy_start  # noqa: E402
import place  # noqa: E402
import running_lucy  # noqa: E402

ROBOT_PACKAGES = ("so_arm101_urdf", "inmoov_urdf", "inmoov_i2_urdf")
EMULATOR_PACKAGE = "lucy_emulator_control"
WARM_UP_DOMAIN_ID = "101"
READY_TIMEOUT_S = 600
RETRY_S = 2


def installed_robot(project_root: Path) -> str | None:
    return next((p for p in ROBOT_PACKAGES if (project_root / "install" / p).is_dir()), None)


def settings_of_its_own(folder: str) -> dict[str, str]:
    return {"ROS_DOMAIN_ID": WARM_UP_DOMAIN_ID, "LUCY_DATA_DIR": f"{folder}/data", "LUCY_CACHE_DIR": f"{folder}/cache"}


def commands(robot: str) -> list[tuple[str, ...]]:
    """The robot counts as started even when its API or its config failed, so they are waited for too."""
    return [("start", f"emulator.robot@{robot}", "--arg", robot, "--wait"),
            *(("start", f"core.{unit}@{robot}", "--wait") for unit in ("api", "config"))]


def start_robot(robot: str, timeout_s: float, clock=time.monotonic, nap=time.sleep) -> bool:
    deadline = clock() + timeout_s
    return all(start(command, deadline, clock, nap) for command in commands(robot))


def start(command: tuple[str, ...], deadline: float, clock, nap) -> bool:
    """Start again after a failure: a first load can outlast the time a unit has to be ready."""
    while (left := deadline - clock()) > 0 and running_lucy.answers():
        try:
            started = running_lucy.lucyctl(*command, stdout=subprocess.DEVNULL, timeout=left)
        except subprocess.TimeoutExpired:
            return False
        if started.returncode == 0:
            return True
        nap(RETRY_S)
    return False


def warm_up(robot: str) -> bool:
    try:
        return lucy_start.start(with_panel=False) is not None and start_robot(robot, READY_TIMEOUT_S)
    finally:
        if running_lucy.answers():
            running_lucy.main("stop")
        lucy_start.PANEL_PORT.unlink(missing_ok=True)


def main(project_root: Path = place.ROOT) -> int:
    robot = installed_robot(project_root)
    if robot is None:
        print("Warm-up skipped: no robot package installed.", flush=True)
        return 0
    if not (project_root / "install" / EMULATOR_PACKAGE).is_dir():
        print("Warm-up skipped: the emulator module is not installed.", flush=True)
        return 0
    if running_lucy.answers():
        print("Warm-up skipped: Lucy is running.", flush=True)
        return 0
    print(f"Starting Lucy once on the emulator ({robot}) so macOS runs its first-load security "
          "checks now, not at your first launch ...", flush=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(settings_of_its_own(folder))
        ready = warm_up(robot)
    outcome = "done" if ready else "stopped before the robot was ready"
    print(f"Warm-up {outcome} in {time.monotonic() - started:.0f}s.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

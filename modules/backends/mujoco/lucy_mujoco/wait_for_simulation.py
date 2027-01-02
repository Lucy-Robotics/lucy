# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""``python -m lucy_mujoco.wait_for_simulation <robot.urdf>``: returns once every servo answers."""

from __future__ import annotations

from pathlib import Path
import sys
import time

from lucy_mujoco.servo_group import servo_groups
from lucy_mujoco.servo_group import ServoGroup
from lucy_mujoco.shared_table import SharedTable

POLL_S = 0.1


def heartbeat_moves(group: ServoGroup) -> bool:
    table = SharedTable.attach(group.node, len(group.joints))
    if table is None:
        return False
    before = table.heartbeat
    time.sleep(POLL_S)
    after = table.heartbeat
    table.detach()
    return after > before


def main() -> None:
    groups = servo_groups(Path(sys.argv[1]).read_text(encoding="utf-8"))
    while not all(heartbeat_moves(group) for group in groups):
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()

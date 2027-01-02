# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Become the Gazebo server of an instance, run by ``scripts/sim.sh``."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence

from .environment import simulator_env
from .world import WORLD_SDF


def server_command(run_dir: Path) -> list[str]:
    """Server only. On Linux EGL renders the cameras without a screen."""
    rendering = ["--headless-rendering"] if sys.platform.startswith("linux") else []
    return ["gz", "sim", "-s", "-r", *rendering, str(run_dir / WORLD_SDF)]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    run_dir = parser.parse_args(argv).run_dir.resolve()
    command = server_command(run_dir)
    os.execvpe(command[0], command, simulator_env(os.environ, run_dir))


if __name__ == "__main__":
    main()

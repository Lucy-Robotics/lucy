#!/usr/bin/env python3

"""
Clean the colcon workspace.

Removes:
    build/
    install/
    log/

Works natively on Windows, Linux, and macOS.
"""

import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root
if str(ROOT) not in sys.path:  # import root of install.py
    sys.path.insert(0, str(ROOT))

from install import remove_build_artifacts  # noqa: E402


def main() -> None:
    remove_build_artifacts(ROOT)


if __name__ == "__main__":
    main()

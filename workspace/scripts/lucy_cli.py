#!/usr/bin/env python3
"""The `lucy` command: the Control Center, updates and the installed modules of this clone.

    lucy                    Control Center (workspace/Lucy.py)
    lucy update             git pull, then install.py (keeps the installed modules)
    lucy install <module>   add modules, then install and build them
    lucy remove <module>    remove modules and their builds
    lucy modules            list the modules, installed ones ticked
    lucy doctor             ROS 2 and workspace checks (pixi run doctor)

install.py puts a `lucy` launcher for this clone on PATH; Lucy.exe runs the same commands.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
ROOT = WORKSPACE.parent
import module_selection  # noqa: E402

INSTALL_ENV = {"LUCY_PIXI_AUTO_UPGRADE": "1"}


def run(command: list[str], extra_env: dict | None = None) -> int:
    try:
        return subprocess.call(command, cwd=ROOT, env={**os.environ, **(extra_env or {})})
    except FileNotFoundError:
        print(f"lucy: {command[0]} not found", file=sys.stderr)
        return 127


def install_py(*args: str) -> int:
    return run([sys.executable, str(WORKSPACE / "install.py"), *args], INSTALL_ENV)


def change_modules(add: list[str], remove: list[str]) -> int:
    """Install the current selection plus `add` minus `remove`."""
    if "core" in remove:
        print("lucy: core is always installed", file=sys.stderr)
        return 2
    cat = module_selection.catalog(ROOT)
    current = module_selection.selected(ROOT, cat)
    types = {m["id"]: m["module_type"] for m in cat["modules"]}
    try:
        module_selection.resolve(add + remove, cat)
        # Firmwares and drivers come back through what requires them, so removing hardware drops them.
        chosen = [m for m in current if types[m] not in module_selection.FOLLOWERS] + add
        wanted = module_selection.resolve([m for m in chosen if m not in remove], cat)
    except ValueError as exc:
        print(f"lucy: {exc}", file=sys.stderr)
        return 2
    kept = [m for m in remove if m in wanted]
    if kept:
        needed_by = sorted({n for k in kept for n in module_selection.required_by(k, wanted, cat)})
        print(f"lucy: cannot remove {', '.join(kept)}: needed by {', '.join(needed_by) or 'Lucy'}",
              file=sys.stderr)
        return 2
    if wanted == current and module_selection.load(ROOT) is not None:
        print("lucy: nothing to change")
        return 0
    return install_py("--modules", ",".join(wanted))


def list_modules() -> int:
    cat = module_selection.catalog(ROOT)
    chosen = set(module_selection.selected(ROOT, cat))
    for m in cat["modules"]:
        print(f"[{'x' if m['id'] in chosen else ' '}] {m['id']:<16} {m['module_type']:<8} {m['description']}")
    print(f"\nPixi environment: {module_selection.environment(chosen, cat)}")
    return 0


def doctor() -> int:
    env = module_selection.current_environment(ROOT)
    return run(["pixi", "run", "-e", env, "doctor"])


def update() -> int:
    if (ROOT / ".git").exists():
        rc = run(["git", "pull", "--ff-only"])
        if rc != 0:
            return rc
    return install_py()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="lucy", description="Lucy robot workspace. Without a command, opens the Control Center.")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("update", help="git pull, then install and build the installed modules")
    for name, verb in (("install", "add"), ("remove", "remove")):
        p = sub.add_parser(name, help=f"{verb} modules (see `lucy modules`)")
        p.add_argument("modules", nargs="+", metavar="module")
    sub.add_parser("modules", help="list the modules")
    sub.add_parser("doctor", help="check ROS 2 and the workspace")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # Options before any command go to the Control Center, e.g. `lucy -ws 1`.
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        return run([sys.executable, str(WORKSPACE / "Lucy.py"), *argv])
    args = parse_args(argv)
    if args.command == "update":
        return update()
    if args.command == "install":
        return change_modules(args.modules, [])
    if args.command == "remove":
        return change_modules([], args.modules)
    if args.command == "modules":
        return list_modules()
    return doctor()


if __name__ == "__main__":
    sys.exit(main())

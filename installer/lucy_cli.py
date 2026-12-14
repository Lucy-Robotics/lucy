#!/usr/bin/env python3
"""The `lucy` command: the Control Center, updates and the modules of this clone.

    lucy                    Control Center (Lucy.py)
    lucy add <module>       pick modules, then install and build what they need
    lucy remove <module>    unpick modules, then remove what nothing needs any more
    lucy install            install and build this clone's selection (also repairs it)
    lucy update             git pull, then lucy install
    lucy list               list the modules: picked, required by a pick, or not installed
    lucy demo               try Lucy without a robot: emulated SO-ARM101 + Control Panel
    lucy doctor             ROS 2 and workspace checks (pixi run doctor)

install.py puts a `lucy` launcher for this clone on PATH; Lucy.exe runs the same commands.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root
import local_environment  # noqa: E402
import module_selection  # noqa: E402

DEMO_ROBOT = "so_arm101_urdf"
INSTALL_ENV = {"LUCY_PIXI_AUTO_UPGRADE": "1"}


def run(command: list[str], extra_env: dict | None = None) -> int:
    sys.stdout.flush()
    # pixi's installer only adds its folder to the PATH of new interactive shells.
    path = os.pathsep.join([str(Path.home() / ".pixi" / "bin"), os.environ.get("PATH", "")])
    try:
        return subprocess.call(command, cwd=ROOT, env={**os.environ, "PATH": path, **(extra_env or {})})
    except FileNotFoundError:
        print(f"lucy: {command[0]} not found", file=sys.stderr)
        return 127


def install_py(*args: str) -> int:
    return run([sys.executable, str(ROOT / "install.py"), *args], INSTALL_ENV)


def change_modules(add: list[str], remove: list[str]) -> int:
    """Pick `add`, unpick `remove`, print what that installs and removes, then install."""
    if "core" in remove:
        print("lucy: core is always installed", file=sys.stderr)
        return 2
    cat = module_selection.catalog(ROOT)
    current = module_selection.load(ROOT) or module_selection.selected(ROOT, cat)
    picks = module_selection.picked(ROOT, cat)
    new_picks = [m for m in picks if m not in remove] + [m for m in add if m not in picks]
    module_selection.resolve(add + remove, cat)
    wanted = module_selection.resolve(new_picks, cat)
    kept = [m for m in remove if m in wanted]
    if kept:
        needed_by = sorted({n for k in kept for n in module_selection.required_by(k, wanted, cat)})
        print(f"lucy: cannot remove {', '.join(kept)}: needed by {', '.join(needed_by) or 'Lucy'}",
              file=sys.stderr)
        return 2
    for sign, ids in (("+", [m for m in wanted if m not in current]), ("-", [m for m in current if m not in wanted])):
        if ids:
            print(f"  {sign} {', '.join(ids)}")
    return install_py("--modules", ",".join(new_picks))


def list_modules() -> int:
    cat = module_selection.catalog(ROOT)
    picks = set(module_selection.picked(ROOT, cat))
    installed = set(module_selection.selected(ROOT, cat))
    for m in cat["modules"]:
        mark = "x" if m["id"] in picks else "+" if m["id"] in installed else " "
        print(f"[{mark}] {m['id']:<16} {m['module_type']:<8} {m['description']}")
    print(f"\n[x] picked  [+] required by a pick\nPixi environment: {module_selection.environment(installed, cat)}")
    return 0


def doctor() -> int:
    env = module_selection.current_environment(ROOT)
    return run(["pixi", "run", "-e", env, "doctor"])


def demo() -> int:
    if sys.platform == "win32":
        print("lucy: `lucy demo` runs on Linux and macOS. On Windows open Lucy.exe, pick SO-ARM101, "
              "Emulator and Control Panel, then start them.", file=sys.stderr)
        return 1
    python = ROOT / ".pixi" / "envs" / module_selection.current_environment(ROOT) / "bin" / "python"
    if not python.is_file() or not (ROOT / "install" / "setup.bash").is_file():
        print("lucy: this clone is not installed yet, run `lucy install`", file=sys.stderr)
        return 1
    if DEMO_ROBOT not in module_selection.selected(ROOT):
        print(f"lucy: the demo needs the SO-ARM101, run `lucy add {DEMO_ROBOT}`", file=sys.stderr)
        return 1
    # Replaces this process, so Ctrl+C reaches only the demo, which then stops its children.
    os.chdir(ROOT)
    path = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home() / ".pixi" / "bin")])
    os.execve(python, [str(python), "-m", "launcher.demo"],
              {**os.environ, "PATH": path, "LUCY_TMUX_SESSION": "lucy_demo"})


def update() -> int:
    if (ROOT / ".git").exists():
        local_environment.restore(ROOT)
        rc = run(["git", "pull", "--ff-only"])
        if rc != 0:
            return rc
    return install_py()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="lucy", description="Lucy robot workspace. Without a command, opens the Control Center.")
    sub = parser.add_subparsers(dest="command")
    for name, verb in (("add", "pick"), ("remove", "unpick")):
        p = sub.add_parser(name, help=f"{verb} modules (see `lucy list`), then install")
        p.add_argument("modules", nargs="+", metavar="module")
    sub.add_parser("install", help="install and build this clone's selection")
    sub.add_parser("update", help="git pull, then install")
    sub.add_parser("list", help="list the modules")
    sub.add_parser("demo", help="try Lucy without a robot: emulated SO-ARM101 and Control Panel, Ctrl+C stops them")
    sub.add_parser("doctor", help="check ROS 2 and the workspace")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        return run([sys.executable, str(ROOT / "Lucy.py"), *argv])
    args = parse_args(argv)
    try:
        return command(args)
    except ValueError as exc:
        print(f"lucy: {exc}", file=sys.stderr)
        return 2


def command(args: argparse.Namespace) -> int:
    if args.command == "add":
        return change_modules(args.modules, [])
    if args.command == "remove":
        return change_modules([], args.modules)
    if args.command == "install":
        return install_py()
    if args.command == "update":
        return update()
    if args.command == "list":
        return list_modules()
    if args.command == "demo":
        return demo()
    return doctor()


if __name__ == "__main__":
    sys.exit(main())

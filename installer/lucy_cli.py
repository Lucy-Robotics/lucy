#!/usr/bin/env python3
"""The `lucy` command: the Control Center, updates and the modules of this clone.

    lucy                    launch screen (Lucy.py), opens the control panel once ready
                            (lucy --no-open skips that, as LUCY_NO_OPEN=1 in .env does)
    lucy add <module>       pick modules, install and build them, then load them in a running Lucy
                            (add --plain to install/update/add/remove for plain line-by-line output)
    lucy remove <module>    unpick modules, remove what nothing needs any more, also from a running Lucy
    lucy new <kind> <name>  write a robot, an addon or a program of your own, from an example
    lucy install            install and build this clone's selection (also repairs it)
    lucy update             git pull, then lucy install
    lucy build              rebuild what changed (install.py build-only)
    lucy list [type]        list the modules, or one type: lucy list robots
    lucy doctor             ROS 2 and workspace checks (pixi run doctor)

install.py puts a `lucy` launcher for this clone on PATH; Lucy.exe runs the same commands.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root
import local_environment  # noqa: E402
import module_selection  # noqa: E402
import new_module  # noqa: E402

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


def plain_flag(plain: bool) -> list[str]:
    return ["--plain"] if plain else []


def install_py(*args: str) -> int:
    return run([sys.executable, str(ROOT / "install.py"), *args], INSTALL_ENV)


def change_modules(add: list[str], remove: list[str], plain: bool = False) -> int:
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
    if set(wanted) == set(current):
        if set(new_picks) != set(picks):
            module_selection.save(ROOT, new_picks, cat)
        names = add or remove
        state = "already installed" if add else "not installed"
        print(f"{', '.join(names)} {'is' if len(names) == 1 else 'are'} {state}, nothing to do."
              + (" lucy install builds everything again." if add else ""))
        return 0
    for sign, ids in (("+", [m for m in wanted if m not in current]), ("-", [m for m in current if m not in wanted])):
        if ids:
            print(f"  {sign} {', '.join(ids)}")
    rc = install_py("--modules", ",".join(new_picks), *plain_flag(plain))
    if rc == 0 and add:
        request_switch(add)
    if rc == 0:
        reload_running_lucyd(add or remove)
    if rc == 0 and restart_running_lucy():
        print(f"Restarting the running Lucy to {'load' if add else 'drop'} {', '.join(add or remove)}.")
    return rc


def request_switch(modules: list[str]) -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from launcher.added_modules import request_switch as write_request

    write_request(modules)


def running_lucyd_address() -> str | None:
    try:
        address = (ROOT / ".lucy" / "run" / "lucyd.addr").read_text().strip()
        host, port = address.rsplit(":", 1)
        socket.create_connection((host.strip("[]"), int(port)), timeout=1).close()
    except (OSError, ValueError):
        return None
    return address


def reload_running_lucyd(changed: list[str]) -> None:
    address = running_lucyd_address()
    if address is None:
        return
    environment = module_selection.current_environment(ROOT)
    if run(["pixi", "run", "-e", environment, "lucyctl", "--", "--address", address, "reload"]) == 0:
        print(f"The running Lucy now follows the change of {', '.join(changed)}.")
    else:
        print("lucy: the running Lucy could not reload its modules, quit it and run lucy again", file=sys.stderr)


def restart_running_lucy() -> bool:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from launcher.instance import clone_launcher_running
    from launcher.robot_switch import request_restart

    if not clone_launcher_running():
        return False
    request_restart()
    return True


def module_types() -> list[str]:
    return list(dict.fromkeys(f"{m['module_type']}s" for m in module_selection.catalog(ROOT)["modules"]))


def one_line(text: str) -> str:
    width = shutil.get_terminal_size().columns
    return text if len(text) <= width else text[: width - 1] + "…"


def list_modules(kind: str = "all") -> int:
    cat = module_selection.catalog(ROOT)
    picks = set(module_selection.picked(ROOT, cat))
    installed = set(module_selection.selected(ROOT, cat))
    for m in cat["modules"]:
        if kind != "all" and f"{m['module_type']}s" != kind:
            continue
        mark = "x" if m["id"] in picks else "+" if m["id"] in installed else " "
        print(one_line(f"[{mark}] {m['id']:<16} {m['module_type']:<8} {m['description']}"))
    print(f"\n[x] picked  [+] required by a pick\nPixi environment: {module_selection.environment(installed, cat)}")
    return 0


def new(kind: str, name: str) -> int:
    known = module_selection.module_ids(module_selection.catalog(ROOT))
    folder = new_module.create(kind, name, ROOT / "modules", known)
    env = module_selection.current_environment(ROOT)
    rc = run(["pixi", "run", "-e", env, "python", "installer/gen_modules.py"])
    if rc == 0:
        if env == module_selection.LOCAL:  # The generation drops its line from pixi.toml.
            cat = module_selection.catalog(ROOT)
            local_environment.ensure(ROOT, module_selection.local_features(module_selection.selected(ROOT, cat), cat))
        print(f"Created {folder}\nInstall it: lucy add {name}")
    return rc


def doctor() -> int:
    env = module_selection.current_environment(ROOT)
    return run(["pixi", "run", "-e", env, "doctor"])


def pull() -> int:
    """git pull, which stops on the modules `lucy new` wrote in the tracked catalog: they are put back after it."""
    name = module_selection.CATALOG.as_posix()
    catalog = ROOT / name
    tracked = local_environment.committed(ROOT, name)
    if not tracked or catalog.read_text(encoding="utf-8") == tracked:
        return run(["git", "pull", "--ff-only"])
    edited = catalog.read_bytes()
    # Not pixi run: the pull may need a newer Pixi, which install.py gets.
    env = ROOT / ".pixi" / "envs" / module_selection.current_environment(ROOT)
    python = env / ("python.exe" if os.name == "nt" else "bin/python")
    rc = (run(["git", "checkout", "--", name]) or run(["git", "pull", "--ff-only"])
          or run([str(python) if python.is_file() else sys.executable, "installer/gen_modules.py"]))
    if rc != 0:
        catalog.write_bytes(edited)
    return rc


def update(plain: bool = False) -> int:
    if (ROOT / ".git").exists():
        local_environment.restore(ROOT)
        rc = pull()
        if rc != 0:
            return rc
    return install_py(*plain_flag(plain))


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(prog="lucy", description="Lucy robot workspace. Without a command, opens the launch screen.")
    parser.add_argument("--no-open", action="store_true",
                        help="launch screen without opening the control panel in the browser (or LUCY_NO_OPEN=1)")
    sub = parser.add_subparsers(dest="command")
    plain_help = "print every line of output instead of the live progress display"
    for name, verb in (("add", "pick"), ("remove", "unpick")):
        p = sub.add_parser(name, help=f"{verb} modules (see `lucy list`), install, then restart a running Lucy")
        p.add_argument("modules", nargs="+", metavar="module")
        p.add_argument("--plain", action="store_true", help=plain_help)
    for name, text in (("install", "install and build this clone's selection"), ("update", "git pull, then install"),
                       ("build", "rebuild what changed")):
        sub.add_parser(name, help=text).add_argument("--plain", action="store_true", help=plain_help)
    new_module.add_arguments(sub.add_parser("new", help="write a robot, an addon or a program of your own"))
    kinds = [*module_types(), "all"]

    def kind(value: str) -> str:
        plural = value if value == "all" or value.endswith("s") else f"{value}s"
        if plural not in kinds:
            raise argparse.ArgumentTypeError(f"unknown {value!r}, choose from {', '.join(kinds)}")
        return plural

    p = sub.add_parser("list", help="list the modules, or one type: lucy list robots",
                       description="List the modules, or only one type of them.", epilog="example: lucy list robots")
    p.add_argument("type", nargs="?", default="all", type=kind,
                   help=f"the type of module to list: {', '.join(kinds)} (default: all)")
    sub.add_parser("doctor", help="check ROS 2 and the workspace")
    return parser, sub.choices


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return build_parser()[0].parse_args(argv)


def complete(words: list[str]) -> list[str]:
    if not words:
        return list(build_parser()[1])
    cat = module_selection.catalog(ROOT)
    if words[0] == "add":
        installed = set(module_selection.selected(ROOT, cat))
        return [m for m in module_selection.module_ids(cat) if m not in installed and m not in words]
    if words[0] == "remove":
        return [m for m in module_selection.picked(ROOT, cat) if m != "core" and m not in words]
    if words[0] == "new" and len(words) == 1:
        return list(new_module.FOLDERS)
    if words[0] == "list" and len(words) == 1:
        return [*module_types(), "all"]
    return []


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["__complete"]:
        try:
            for candidate in complete(argv[1:]):
                print(candidate)
        except (OSError, ValueError):
            pass
        return 0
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
        return change_modules(args.modules, [], args.plain)
    if args.command == "remove":
        return change_modules([], args.modules, args.plain)
    if args.command == "new":
        return new(args.kind, args.name)
    if args.command == "install":
        return install_py(*plain_flag(args.plain))
    if args.command == "update":
        return update(args.plain)
    if args.command == "build":
        return install_py("build-only", *plain_flag(args.plain))
    if args.command == "list":
        return list_modules(args.type)
    return doctor()


if __name__ == "__main__":
    sys.exit(main())

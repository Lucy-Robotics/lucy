#!/usr/bin/env python3
"""The `lucy` command, the same in a clone and in the prebuilt Lucy.

    lucy                    start Lucy: the control panel and the TUI (lucy --no-open keeps the browser closed,
                            as LUCY_NO_OPEN=1 does)
    lucy add <module>       add modules: of the catalog by name, of another maker by the address of its Git repository
                            (add --plain to install/update/add/remove for plain line-by-line output)
    lucy remove <module>    remove modules, and what nothing needs any more
    lucy new <kind> <name>  write a robot, an addon or a program of your own, from an example
    lucy dev                show each change of your modules as soon as you save it
    lucy update             update Lucy and the modules of other makers
    lucy list [type]        list the modules, or one type: lucy list robots
    lucy stop               stop Lucy and its robot
    lucy install            install and build this clone's selection (also repairs it)
    lucy install --dev      replace the prebuilt Lucy by its source code, to change Lucy itself (Linux and macOS)
    lucy build              rebuild what changed
    lucy doctor             ROS 2 checks
    lucy allow-usb          Linux: let Lucy open the USB port of a real robot

A clone builds the modules of the catalog; the prebuilt Lucy downloads them already built.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import module_selection
import new_module
from env_file import load_dotenv
from place import IS_CLONE, MODULES, ROOT

INSTALL_ENV = {"LUCY_PIXI_AUTO_UPGRADE": "1"}


def run(command: list[str], extra_env: dict | None = None) -> int:
    sys.stdout.flush()
    # pixi's installer only adds its folder to the PATH of new interactive shells.
    path = os.pathsep.join([str(Path.home() / ".pixi" / "bin"), os.environ.get("PATH", "")])
    interrupted = []
    # Ctrl-C reaches the command too, which ends by itself: `lucy dev` first stops Lucy.
    # Not SIG_IGN: the command would inherit it.
    before = signal.signal(signal.SIGINT, lambda *_: interrupted.append(True))
    try:
        rc = subprocess.call(command, cwd=ROOT, env={**os.environ, "PATH": path, **(extra_env or {})})
    except FileNotFoundError:
        print(f"lucy: {command[0]} not found", file=sys.stderr)
        return 127
    finally:
        signal.signal(signal.SIGINT, before)
    if interrupted and rc:
        raise KeyboardInterrupt  # What would come next does not run.
    return rc


def in_lucy(script: str, *args: str) -> int:
    """Run a script of Lucy with the Python and the ROS of Lucy, which already run this one in the package."""
    if not IS_CLONE:
        return run([sys.executable, str(ROOT / script), *args])
    environment = module_selection.current_environment(ROOT)
    load_dotenv(ROOT)  # Before Pixi, whose activation reads the DDS settings.
    return run(["pixi", "run", "-e", environment, "python", script, *args])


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
        in_lucy("installer/running_lucy.py", "reload")
    if rc == 0 and restart_running_lucy():
        print(f"Restarting the running Lucy to {'load' if add else 'drop'} {', '.join(add or remove)}.")
    return rc


def request_switch(modules: list[str]) -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from launcher.added_modules import request_switch as write_request

    write_request(modules)


def is_address(word: str) -> bool:
    return any(separator in word for separator in "/\\:")


def needs_build() -> bool:
    """A module of the user holds ROS code, or needs a module that is not installed yet."""
    cat = module_selection.catalog(ROOT)
    of_user = [ROOT / m["path"] for m in cat["modules"] if m.get("user")]
    return (set(module_selection.selected(ROOT, cat)) != set(module_selection.load(ROOT) or [])
            or any(any(folder.rglob("package.xml")) for folder in of_user))


def use_user_modules(plain: bool = False) -> int:
    """Build what the modules of the user need, then have a running Lucy follow them."""
    if IS_CLONE:
        rc = install_py(*plain_flag(plain)) if needs_build() else 0
    else:
        rc = in_lucy("installer/prebuilt/panel_build.py")
    in_lucy("installer/running_lucy.py", "reload", "--restart")
    return rc


def pick_in_package(command: str, modules: list[str]) -> int:
    return in_lucy("installer/prebuilt/pick_modules.py", command, *modules) or use_user_modules()


def change(command: str, of_user: list[str], of_lucy: list[str], plain: bool) -> int:
    for module in of_user:
        rc = in_lucy("installer/module_commands.py", command, "--", module)
        if rc:
            if module != of_user[0]:
                use_user_modules(plain)  # Those before it are in place.
            return rc
    rc = use_user_modules(plain) if of_user else 0
    if rc or not of_lucy:
        return rc
    if not IS_CLONE:
        return pick_in_package(command, of_lucy)
    return change_modules(**{"add": [], "remove": [], command: of_lucy}, plain=plain)


def add(words: list[str], plain: bool = False) -> int:
    # The scripts run from the folder of Lucy, and so does this one in the package: its launcher says where the user is.
    here = os.environ.get("LUCY_CALLER_DIR", "")
    paths = [(word, os.path.abspath(os.path.join(here, word))) for word in words if is_address(word)]
    shared = [path if os.path.isdir(path) else word for word, path in paths]
    return change("add", shared, [word for word in words if not is_address(word)], plain)


def remove(names: list[str], plain: bool = False) -> int:
    cat = module_selection.catalog(ROOT)
    # A module that was left out is only a folder.
    written = {manifest.parent.name for manifest in MODULES.glob("*/*/module.toml")}
    of_user = {*module_selection.user_ids(cat), *written - set(module_selection.module_ids(cat))}
    return change("remove", [n for n in names if n in of_user], [n for n in names if n not in of_user], plain)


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
    picks = {*module_selection.picked(ROOT, cat), *module_selection.user_ids(cat)}
    installed = set(module_selection.selected(ROOT, cat))
    for m in cat["modules"]:
        if kind != "all" and f"{m['module_type']}s" != kind:
            continue
        mark = "x" if m["id"] in picks else "+" if m["id"] in installed else " "
        print(one_line(f"[{mark}] {m['id']:<16} {m['module_type']:<8} {m['description']}"))
    print("\n[x] picked  [+] required by a pick" + (
        f"\nPixi environment: {module_selection.environment(installed, cat)}" if IS_CLONE else ""))
    return 0


def new(kind: str, name: str) -> int:
    rc = in_lucy("installer/module_commands.py", "new", kind, name)
    # Only a program starts with the robot.
    return rc or in_lucy("installer/running_lucy.py", "reload", *(["--restart"] if kind == "program" else []))


def update(plain: bool = False) -> int:
    if IS_CLONE and (ROOT / ".git").exists():
        import local_environment

        local_environment.restore(ROOT)
        rc = run(["git", "pull", "--ff-only"])
        if rc != 0:
            return rc
        if module_selection.current_environment(ROOT) == module_selection.LOCAL:
            # The next script runs in it, before install.py.
            cat = module_selection.catalog(ROOT)
            local_environment.ensure(ROOT, module_selection.local_features(module_selection.selected(ROOT, cat), cat))
    updated = in_lucy("installer/module_commands.py", "update")
    if IS_CLONE:
        return install_py(*plain_flag(plain)) or updated
    print("To update Lucy itself, run its install command again in the same folder.")
    return use_user_modules() or updated


def install(plain: bool = False) -> int:
    if IS_CLONE:
        return install_py(*plain_flag(plain))
    print("The prebuilt Lucy is installed by its install command: run it again in the same folder to repair it.")
    return 1


def build(plain: bool = False) -> int:
    return install_py("build-only", *plain_flag(plain)) if IS_CLONE else in_lucy("installer/prebuilt/panel_build.py")


def start(argv: list[str]) -> int:
    """A clone first checks its tools and its build."""
    if IS_CLONE:
        return run([sys.executable, str(ROOT / "Lucy.py"), *argv])
    args = [word for word in argv if word != "--no-open"]
    return run([sys.executable, str(ROOT / "installer/lucy_start.py"), *args], {"LUCY_NO_OPEN": "1"} if args != argv else None)


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(prog="lucy", description="Lucy robot workspace. Without a command, opens the launch screen.")
    parser.add_argument("--no-open", action="store_true",
                        help="launch screen without opening the control panel in the browser (or LUCY_NO_OPEN=1)")
    sub = parser.add_subparsers(dest="command")
    plain_help = "print every line of output instead of the live progress display"
    for name, text in (("add", "add modules: a name of `lucy list`, or the address of a Git repository"),
                       ("remove", "remove modules, and what nothing needs any more")):
        p = sub.add_parser(name, help=text)
        p.add_argument("modules", nargs="+", metavar="module")
        p.add_argument("--plain", action="store_true", help=plain_help)
    for name, text in (("install", "install and build this clone's selection"),
                       ("update", "update Lucy and the modules of other makers"),
                       ("build", "rebuild what changed")):
        sub.add_parser(name, help=text).add_argument("--plain", action="store_true", help=plain_help)
    # The launcher of the prebuilt Lucy runs it. A clone already is what it gives.
    sub.choices["install"].add_argument("--dev", action="store_true", help="replace the prebuilt Lucy by its source code")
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
    for name, text in (("dev", "show each change of your modules as soon as you save it"),
                       ("stop", "stop Lucy and its robot"), ("doctor", "check ROS 2"),
                       ("allow-usb", "Linux: let Lucy open the USB port of a real robot")):
        sub.add_parser(name, help=text)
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
        removable = [*module_selection.picked(ROOT, cat), *module_selection.user_ids(cat)]
        return [m for m in removable if m != "core" and m not in words]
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
    try:
        if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
            return start(argv)
        return command(parse_args(argv))
    except ValueError as exc:
        print(f"lucy: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


SCRIPTS = {"dev": ("installer/lucy_dev.py",), "stop": ("installer/running_lucy.py", "stop"),
           "doctor": ("launcher/scripts/ros_doctor.py",),
           "allow-usb": ("modules/backends/hardware/scripts/firmware_usb_access.py",)}


def command(args: argparse.Namespace) -> int:
    if args.command in SCRIPTS:
        return in_lucy(*SCRIPTS[args.command])
    if args.command == "new":
        return new(args.kind, args.name)
    if args.command == "list":
        return list_modules(args.type)
    if args.command in ("add", "remove"):
        return {"add": add, "remove": remove}[args.command](args.modules, args.plain)
    if args.command == "install" and args.dev and not IS_CLONE:  # Its launcher did not take it.
        raise ValueError("on Linux and macOS, run: lucy install --dev [options]")
    return {"install": install, "update": update, "build": build}[args.command](args.plain)


if __name__ == "__main__":
    sys.exit(main())

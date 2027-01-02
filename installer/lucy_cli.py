#!/usr/bin/env python3
"""
Lucy's commands:

    lucy                    start Lucy: the control panel and the TUI (--no-open: without the browser)
    lucy stop               stop Lucy and its robot
    lucy list [type]        list the modules, or one type: lucy list robots
    lucy add <module>       add modules: a name of `lucy list`, or the address of a Git repository
    lucy remove <module>    remove modules, and what nothing needs any more
    lucy new <kind> <name>  write a robot, an addon or a program of your own, from an example
    lucy dev                show each change of your modules as soon as you save it
    lucy update             update Lucy and the modules of other makers
    lucy install            install and build the selected modules (also repairs them)
    lucy build              rebuild what changed
    lucy doctor             check ROS 2
    lucy allow-usb          Linux: let Lucy open the USB port of a real robot
    lucy uninstall          remove Lucy from this computer
    lucy help <command>     explain a command
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import module_selection
import new_module
from env_file import load_dotenv
from place import MODULES, ROOT, pixi_run, uses_packages

INSTALL_ENV = {"LUCY_PIXI_AUTO_UPGRADE": "1"}


def run(command: list[str], extra_env: dict | None = None) -> int:
    sys.stdout.flush()
    # pixi's installer only adds its folder to the PATH of new interactive shells.
    path = os.pathsep.join([str(Path.home() / ".pixi" / "bin"), os.environ.get("PATH", "")])
    received = []
    # Ctrl-C, and the SIGTERM of lucyd, reach the command too, which ends by itself: `lucy dev` first stops Lucy.
    # Not SIG_IGN: the command would inherit it.
    before = {number: signal.signal(number, lambda caught, _: received.append(caught)) for number in (signal.SIGINT, signal.SIGTERM)}
    try:
        rc = subprocess.call(command, cwd=ROOT, env={**os.environ, "PATH": path, **(extra_env or {})})
    except FileNotFoundError:
        print(f"lucy: {command[0]} not found", file=sys.stderr)
        return 127
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    if signal.SIGTERM in received:
        sys.exit(128 + signal.SIGTERM)
    if received and rc:
        raise KeyboardInterrupt  # What would come next does not run.
    return rc


def in_lucy(script: str, *args: str) -> int:
    """Run a script of Lucy with the Python and the ROS of Lucy."""
    load_dotenv(ROOT)  # Before Pixi, whose activation reads the DDS settings.
    pixi = pixi_run() if uses_packages() else ["pixi", "run", "-e", module_selection.current_environment(ROOT)]
    return run([*pixi, "python", script, *args])


def plain_flag(plain: bool) -> list[str]:
    return ["--plain"] if plain else []


def install_modules(*args: str) -> int:
    """Install and compile what the selection needs."""
    if uses_packages():
        rc = in_lucy("installer/packages.py", "build", *(arg for arg in args if arg not in ("build-only", "--plain")))
    else:
        rc = run([sys.executable, str(ROOT / "install.py"), *args], INSTALL_ENV)
    if rc == 0:
        in_lucy("installer/module_sizes.py")
    return rc


def change_modules(add: list[str], remove: list[str], plain: bool = False) -> int:
    """Pick `add`, unpick `remove`, print what that installs and removes, then install."""
    if not add and not remove:
        return 0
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
    # With packages, a firmware another module needs is compiled only once it is picked itself.
    if set(wanted) == set(current) and not (uses_packages() and (set(new_picks) - set(picks) or add and is_build_outdated())):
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
    rc = install_modules("--modules", ",".join(new_picks), *plain_flag(plain))
    if rc == 0 and add:
        request_switch(add)
    if rc == 0:
        in_lucy("installer/running_lucy.py", "reload")
    if rc == 0 and restart_running_lucy():
        print(f"Restarting the running Lucy to {'load' if add else 'drop'} {', '.join(add or remove)}.")
    return rc


def is_build_outdated() -> bool:
    import packages

    return not packages.is_current()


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
    rc = install_modules(*plain_flag(plain)) if uses_packages() or needs_build() else 0
    in_lucy("installer/running_lucy.py", "reload", "--restart")
    return rc


def change_user_modules(command: str, modules: list[str], plain: bool) -> int:
    for module in modules:
        rc = in_lucy("installer/module_commands.py", command, "--", module)
        if rc:
            if module != modules[0]:
                use_user_modules(plain)  # Those before it are in place.
            return rc
    return use_user_modules(plain) if modules else 0


def add(words: list[str], plain: bool = False) -> int:
    paths = [(word, os.path.abspath(word)) for word in words if is_address(word)]  # The scripts run from the folder of Lucy.
    shared = [path if os.path.isdir(path) else word for word, path in paths]
    return change_user_modules("add", shared, plain) or change_modules([word for word in words if not is_address(word)], [], plain)


def remove(names: list[str], plain: bool = False, add: list[str] | None = None) -> int:
    cat = module_selection.catalog(ROOT)
    # A module that was left out is only a folder.
    written = {manifest.parent.name for manifest in MODULES.glob("*/*/module.toml")}
    of_user = {*module_selection.user_ids(cat), *written - set(module_selection.module_ids(cat))}
    return (change_user_modules("remove", [n for n in names if n in of_user], plain)
            or change_modules(add or [], [n for n in names if n not in of_user], plain))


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
        "" if uses_packages() else f"\nPixi environment: {module_selection.environment(installed, cat)}"))
    return 0


def new(kind: str, name: str) -> int:
    rc = in_lucy("installer/module_commands.py", "new", kind, name)
    # Only a program starts with the robot.
    return rc or in_lucy("installer/running_lucy.py", "reload", *(["--restart"] if kind == "program" else []))


def update(plain: bool = False) -> int:
    if uses_packages():
        rc = in_lucy("installer/packages.py", "update")
        if rc:
            return rc
    elif (ROOT / ".git").exists():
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
    return install_modules(*plain_flag(plain)) or updated


def install(plain: bool = False) -> int:
    return install_modules(*plain_flag(plain))


def build(plain: bool = False) -> int:
    return install_modules("build-only", *plain_flag(plain))


def compile_changes() -> None:
    """What the user edited runs without a command to build it. When it does not compile, Lucy starts without it."""
    import packages
    import user_modules

    with contextlib.redirect_stderr(io.StringIO()):  # lucy_start.py says what it leaves out.
        user_modules.load()
    if not packages.is_current() and install_modules() and sys.stdin.isatty():
        input("\nLucy starts without your last changes. Press Enter to go on.")


def start(argv: list[str]) -> int:
    if not uses_packages():  # Its tools and its build are checked first.
        return run([sys.executable, str(ROOT / "Lucy.py"), *argv])
    compile_changes()
    if "--no-open" in argv:
        os.environ["LUCY_NO_OPEN"] = "1"
    return in_lucy("installer/lucy_start.py", *(word for word in argv if word != "--no-open"))


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(prog="lucy", usage="lucy [command]")
    parser.add_argument("--no-open", action="store_true",
                        help="launch screen without opening the control panel in the browser (or LUCY_NO_OPEN=1)")
    sub = parser.add_subparsers(dest="command", prog="lucy")
    plain_help = "print every line of output instead of the live progress display"
    for name, text in (("add", "add modules: a name of `lucy list`, or the address of a Git repository"),
                       ("remove", "remove modules, and what nothing needs any more")):
        p = sub.add_parser(name, description=text)
        p.add_argument("modules", nargs="+", metavar="module")
        p.add_argument("--plain", action="store_true", help=plain_help)
    for name, text in (("install", "install and build the selected modules (also repairs them)"),
                       ("update", "update Lucy and the modules of other makers"),
                       ("build", "rebuild what changed")):
        sub.add_parser(name, description=text).add_argument("--plain", action="store_true", help=plain_help)
    new_module.add_arguments(sub.add_parser("new", description="write a robot, an addon or a program of your own"))
    kinds = [*module_types(), "all"]

    def kind(value: str) -> str:
        plural = value if value == "all" or value.endswith("s") else f"{value}s"
        if plural not in kinds:
            raise argparse.ArgumentTypeError(f"unknown {value!r}, choose from {', '.join(kinds)}")
        return plural

    p = sub.add_parser("list", description="list the modules, or only one type of them", epilog="example: lucy list robots")
    p.add_argument("type", nargs="?", default="all", type=kind,
                   help=f"the type of module to list: {', '.join(kinds)} (default: all)")
    for name, text in (("dev", "show each change of your modules as soon as you save it"),
                       ("stop", "stop Lucy and its robot"), ("doctor", "check ROS 2"),
                       ("allow-usb", "Linux: let Lucy open the USB port of a real robot"),
                       ("uninstall", "remove Lucy from this computer, after a confirmation"),
                       ("help", "list the commands, or explain one: lucy help add")):
        sub.add_parser(name, description=text)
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
    if words[0] == "help" and len(words) == 1:
        return list(build_parser()[1])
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
    if argv[:1] == ["help"]:
        argv = [*argv[1:2], "--help"]
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    try:
        if not argv or argv[0].startswith("-"):
            return start(argv)
        if argv[0] == "__change":  # The unit lucy.change@ of modules/lucy.
            words = argv[1].split("+")
            return remove([word[1:] for word in words if word.startswith("-")], add=[word for word in words if not word.startswith("-")])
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
    if args.command == "dev" and uses_packages():
        compile_changes()
    if args.command in SCRIPTS:
        return in_lucy(*SCRIPTS[args.command])
    if args.command == "uninstall":
        import uninstall

        return uninstall.main(stop=lambda: in_lucy(*SCRIPTS["stop"]))
    if args.command == "new":
        return new(args.kind, args.name)
    if args.command == "list":
        return list_modules(args.type)
    if args.command in ("add", "remove"):
        return {"add": add, "remove": remove}[args.command](args.modules, args.plain)
    return {"install": install, "update": update, "build": build}[args.command](args.plain)


if __name__ == "__main__":
    sys.exit(main())

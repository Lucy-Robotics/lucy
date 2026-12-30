"""Lucy from its packages, already built. A module that has none, or that changed since, is compiled over them.

    packages.py build [--modules a,b]    use these modules, or those already picked, and compile what they need
    packages.py update                   move this clone and its packages to the last release

.lucy/packages holds the pixi.toml and pixi.lock that install them, and `commit`, what they were built from.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clones  # noqa: E402
import module_selection  # noqa: E402
import place  # noqa: E402
from lanes import Lanes  # noqa: E402
from place import GIT  # noqa: E402
from prebuilt import module_packages, panel_build  # noqa: E402
from progress import INSTALL_LOG, ReportedProgress, display_class  # noqa: E402

ROOT, FOLDER, MANIFEST = place.ROOT, place.PACKAGES, place.PACKAGES / "pixi.toml"
RELEASE = "https://github.com/Lucy-Robotics/lucy/releases/latest/download"
COMPILED = ROOT / ".lucy" / "compiled.json"
# Every other package is compiled against these.
SHARED = ("pixi.toml", "modules/core/msgs/")
LUCYD = "apps/lucyd/"
# What is built, in this order, and the step that shows it.
PARTS = {"ros": "Building ROS packages", "lucyd": "Building lucyd", "panel": "Building the control panel"}
# install.sh writes it too.
PUBLISHED = "refs/remotes/release/packages"


def git(*command: str) -> str:
    return subprocess.run([GIT, *command], cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout


def packaged_commit() -> str:
    """What the packages were built from. A remote branch keeps it known as published, even without the packages."""
    commit = (FOLDER / "commit").read_text(encoding="utf-8").strip()
    if subprocess.run([GIT, "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT, stderr=subprocess.DEVNULL).returncode:
        git("fetch", "--quiet", "--depth", "1", "origin", commit)
    git("update-ref", PUBLISHED, commit)
    return commit


def changed_files() -> list[str]:
    """Those of Lucy that are not as in the packages."""
    listed = git("diff", "--name-only", "-z", packaged_commit()) + git("ls-files", "-z", "--others", "--exclude-standard")
    return [name for name in listed.split("\0") if name]


def files_in(folder: Path) -> list[str]:
    return [path.relative_to(ROOT).as_posix() for path in sorted(folder.rglob("*"))
            if path.is_file() and not {".git", "node_modules", "__pycache__"} & set(path.relative_to(folder).parts)]


def ros_packages() -> dict[str, Path]:
    return {ElementTree.parse(path).findtext("name"): path.parent for path in ROOT.glob("modules/**/package.xml")}


def to_compile(modules: list[str], picks: list[str], catalog: dict) -> dict:
    """The ROS packages without an up-to-date conda package, and the files that decide it."""
    changed = changed_files()
    shared = sorted({name for name in changed if name.startswith(SHARED)})
    if shared:
        raise ValueError(f"{', '.join(shared)} changed, and every module depends on it. "
                         "To compile all of Lucy: python3 install.py")
    folders = ros_packages()
    of_lucy = module_packages.of_lucy(catalog)
    packaged = {*module_packages.in_lucy(of_lucy), *(m["id"] for m in module_packages.packaged(of_lucy))}
    ros, files = [], [name for name in changed if name.startswith(LUCYD)]
    for module in (m for m in catalog["modules"] if m["id"] in modules):
        # The firmware of a board takes long to compile, and a simulated robot needs none: only when it is picked.
        if module["module_type"] in module_selection.FOLLOWERS and module["id"] not in {*packaged, *picks}:
            continue
        home = ROOT / module["path"]
        names = [name for name, folder in folders.items() if home in (folder, *folder.parents)] if module.get("user") else module["packages"]
        for name in names:
            inside = f"{folders[name].relative_to(ROOT).as_posix()}/"
            own = files_in(folders[name]) if module.get("user") else [file for file in changed if file.startswith(inside)]
            if own or module["id"] not in packaged:
                ros.append(name)
                files += own
    return {"modules": modules, "ros": sorted(ros), "panel": panel_build.fingerprint(changed),
            "files": {name: (ROOT / name).stat().st_mtime_ns if (ROOT / name).exists() else None for name in files}}


def picked(catalog: dict) -> list[str]:
    if module_selection.is_new_clone(ROOT):
        return module_selection.profile("default", catalog)
    return module_selection.picked(ROOT, catalog)


def is_current() -> bool:
    """Nothing changed since what is compiled."""
    catalog = module_selection.catalog(ROOT)
    picks = picked(catalog)
    try:
        wanted = to_compile(module_selection.resolve(picks, catalog), picks, catalog)
        return json.loads(COMPILED.read_text(encoding="utf-8")) == wanted
    except (OSError, ValueError, subprocess.CalledProcessError):
        return False


def run_shown(command: list[str]) -> None:
    subprocess.run(command, cwd=ROOT, check=True)


@contextlib.contextmanager
def steps(planned: list[str]) -> Iterator[tuple[Callable, Callable]]:
    """`log`, which opens a step, and what runs a command in it. In a terminal, Pixi and colcon show their own progress."""
    if display_class() is not ReportedProgress:
        yield lambda message: None, run_shown
        return
    lanes = Lanes(ReportedProgress(planned, log_path=INSTALL_LOG))
    lane = lanes.lane()
    try:
        yield lane.log, lane.run_command
    except KeyboardInterrupt:
        lanes.cancel()
        raise
    except BaseException:
        lane.close(False)
        raise
    finally:
        lanes.display.close()


def install(features: list[str], run: Callable) -> bool:
    """On a failure, such as no internet, or when it is stopped, Lucy stays as it was."""
    declared = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))["environments"]["default"].get("features", [])
    if features == declared:
        return True  # Already installed by the `pixi run` that started this script.
    before = {path: path.read_bytes() for path in (MANIFEST, FOLDER / "pixi.lock")}
    names = [word for feature in features for word in ("--feature", feature)]
    try:
        for command in (["pixi", "workspace", "environment", "add", "default", *names, "--solve-group", "lucy", "--force"],
                        [sys.executable, str(ROOT / "installer" / "pixi_install.py")]):
            run([*command, "--manifest-path", str(MANIFEST)])
    except BaseException as error:
        for path, content in before.items():
            path.write_bytes(content)
        if isinstance(error, subprocess.CalledProcessError):
            return False
        raise
    return True


def compile_ros(names: list[str]) -> None:
    for folder in (ROOT / "install").glob("*/"):
        if folder.name not in names:
            shutil.rmtree(folder)
            shutil.rmtree(ROOT / "build" / folder.name, ignore_errors=True)
    if not names:
        shutil.rmtree(ROOT / "install", ignore_errors=True)
        return
    print(f"Packages to compile: {len(names)} ({', '.join(names)})", flush=True)
    if any(name in names for name in ("lucy_mcu_bridge", "lucy_rp2040")):
        subprocess.run([sys.executable, "modules/backends/hardware/scripts/firmware_setup.py"], cwd=ROOT, check=True)
    # Only their folders: colcon warns about each package it sees and does not build.
    folders = ros_packages()
    subprocess.run(["colcon", "build", "--symlink-install", "--base-paths", *(str(folders[name]) for name in names),
                    "--packages-select", *names, "--cmake-args", "-GNinja", "-DCMAKE_BUILD_TYPE=Release", "-Wno-dev"], cwd=ROOT, check=True)
    subprocess.run(["bash", "installer/macos/link_workspace_libs.sh"], cwd=ROOT, check=True)


def compile_lucyd(changed: bool) -> None:
    if changed:
        subprocess.run(["cargo", "build", "--release", "--manifest-path", f"{LUCYD}Cargo.toml"], cwd=ROOT, check=True)
    else:
        shutil.rmtree(ROOT / LUCYD / "target", ignore_errors=True)


def needs_build(part: str, wanted: dict) -> bool:
    return any(name.startswith(LUCYD) for name in wanted["files"]) if part == "lucyd" else bool(wanted[part])


def build_part(part: str, wanted: dict) -> bool:
    """Build it, or remove what was built of it when the packages have it as it is."""
    if part == "panel":
        return panel_build.build(wanted["panel"])
    try:
        if part == "ros":
            compile_ros(wanted["ros"])
        else:
            compile_lucyd(needs_build(part, wanted))
    except subprocess.CalledProcessError:
        print("Lucy did not compile: fix what is wrong above, then run lucy build.", file=sys.stderr)
        return False
    return True


def build_installed(part: str) -> bool:
    catalog, picks = module_selection.catalog(ROOT), module_selection.picked(ROOT)
    return build_part(part, to_compile(module_selection.selected(ROOT, catalog), picks, catalog))


def build(names: list[str] | None = None) -> int:
    clones.remember(ROOT)
    catalog = module_selection.catalog(ROOT)
    picks = picked(catalog) if names is None else names
    modules = module_selection.resolve(picks, catalog)
    wanted = to_compile(modules, picks, catalog)
    offered = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))["environments"]["modules"]["features"]
    needed = [part for part in PARTS if needs_build(part, wanted)]
    needs_tools = "ros" in needed or "lucyd" in needed
    installing = "Installing packages"
    with steps([installing, *(PARTS[part] for part in needed)]) as (log, run):
        log(f"{installing} ...")
        if not install([m for m in modules if m in offered] + (["build"] if needs_tools else []), run):
            return 1
        module_selection.save(ROOT, picks, catalog)
        for part in PARTS:
            if part not in needed:
                build_part(part, wanted)
                continue
            log(f"{PARTS[part]} ...")
            # In a new process: this one was started without the tools that were just installed.
            try:
                run([*place.pixi_run(), "python", "installer/packages.py", part])
            except subprocess.CalledProcessError:
                return 1
    COMPILED.write_text(json.dumps(wanted, indent=2) + "\n", encoding="utf-8")
    return 0


def update() -> int:
    """The clone follows the packages, never the branch: the next release is there before its packages are."""
    address = f"{os.environ.get('LUCY_RELEASE') or RELEASE}/lucy-prebuilt.tar.gz"
    with tempfile.TemporaryDirectory(dir=FOLDER.parent) as download:
        try:
            urllib.request.urlretrieve(address, f"{download}/archive")
            with tarfile.open(f"{download}/archive") as archive:
                archive.extractall(download, filter="data")
            if git("branch", "--show-current").strip() == "master":
                commit = Path(download, "commit").read_text(encoding="utf-8").strip()
                git("fetch", "--quiet", "origin", f"+{commit}:{PUBLISHED}")
                git("merge", "--quiet", "--ff-only", commit)
            else:
                git("pull", "--quiet", "--ff-only")
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"Lucy stays as it was: {address if isinstance(error, OSError) else 'Git could not update it'}", file=sys.stderr)
            return 1
        for name in ("pixi.toml", "pixi.lock", "commit"):
            Path(download, name).replace(FOLDER / name)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build", "update", *PARTS])
    parser.add_argument("--modules", type=module_selection.parse_list)
    args = parser.parse_args()
    try:
        if args.command == "build":
            return build(args.modules)
        return update() if args.command == "update" else 0 if build_installed(args.command) else 1
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"lucy: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

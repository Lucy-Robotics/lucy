import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PREFIX = "opt/lucy"
INSTALLED = ("lucy", "lucy-mujoco")
NEVER_RUN_ON_THE_PHONE = re.compile("|".join((
    "cmake", "cppcheck", "uncrustify", "ruby", "gz-tools", "libgz-tools", "pkg-config", "ld_impl_.*", ".*-devel", "gtest", "gmock",
    "ros2-ament-(cmake.*|lint.*|cppcheck|cpplint|copyright|flake8|pep257|uncrustify|xmllint|package)", "ros2-rosidl-(default|core)-generators",
    "ros2-rosidl-generator-(c|cpp|rs|type-description)", "ros2-launch-testing.*", "ros2-sros2.*", "ros2-.*-cmake.*",
    "ros2-(foonathan-memory|gz-.*|sdformat|uncrustify|gtest|gmock)-vendor", "pytest", "flake8.*", "pydocstyle", "pycodestyle", "pyflakes",
    "catkin_pkg", "rosdistro", "setuptools", "etils", "absl-py", "fsspec", "graphviz", "glfw", "pyglfw", "pyopengl", "libgl", "libegl", "libopengl",
    "tk", "ncurses", "readline", "libsqlite", "libpython", "libboost.*", "libarchive", "libcurl", "tzdata",
    "ros2-sdformat-urdf", "ros2-rmw-(fastrtps|cyclonedds|connextdds).*",
)))
UBUNTU_PACKAGES_KEPT = {"base-files", "base-passwd", "bash", "coreutils", "dash", "debianutils", "findutils", "grep", "hostname", "libacl1", "libattr1", "libc-bin",
          "libc6", "libgmp10", "libpcre2-8-0", "libselinux1", "libssl3t64", "libtinfo6", "mawk", "sed"}
UNUSED_PARTS_OF_KEPT_PACKAGES = (
    "opt/lucy/conda-meta", "opt/lucy/include", "opt/lucy/lib/cmake", "opt/lucy/lib/pkgconfig", "opt/lucy/lib/**/*.a",
    *(f"opt/lucy/share/{name}" for name in ("doc", "man", "info", "locale", "gir-1.0", "icons", "terminfo", "mujoco", "zsh")),
    *(f"opt/lucy/lib/python3.14/{name}" for name in ("config-*", "test", "idlelib", "ensurepip", "tkinter", "turtledemo")),
    *(f"opt/lucy/lib/python3.14/lib-dynload/{module}*" for module in ("_curses", "_sqlite3", "_tkinter", "readline")),
    "opt/lucy/lib/python3.14/site-packages/**/tests", "opt/lucy/lib/libsimulate.so", "opt/lucy/bin/mujoco-simulate",
    "opt/lucy/bin/eu-*", "opt/lucy/bin/debuginfod*", "opt/lucy/lib/libdebuginfod*", "usr/sbin/update-passwd", "usr/lib/aarch64-linux-gnu/gconv", "usr/lib/aarch64-linux-gnu/perl-base",
    "var/cache", "var/lib/apt", "var/lib/dpkg",
)


def conda_packages(prefix: Path) -> dict[str, dict]:
    return {meta["name"]: meta for meta in (json.loads(path.read_text()) for path in (prefix / "conda-meta").glob("*.json"))}


def kept_conda_packages(packages: dict[str, dict]) -> set[str]:
    kept, todo = set(), list(INSTALLED)
    while todo:
        name = todo.pop()
        if name in packages and name not in kept and not NEVER_RUN_ON_THE_PHONE.fullmatch(name):
            kept.add(name)
            todo += [depend.split()[0] for depend in packages[name]["depends"]]
    return kept


def unused_conda_files(prefix: Path) -> set[str]:
    packages = conda_packages(prefix)
    kept = kept_conda_packages(packages)
    print(f"{len(kept)} conda packages of {len(packages)} kept")
    return {f"{PREFIX}/{file}" for file in files_only_of(packages.keys() - kept, {name: meta["files"] for name, meta in packages.items()})}


def unused_ubuntu_files(root: Path) -> set[str]:
    lists = {path.name.removesuffix(".list").partition(":")[0]: path.read_text().split() for path in (root / "var/lib/dpkg/info").glob("*.list")}
    return {file.lstrip("/") for file in files_only_of(lists.keys() - UBUNTU_PACKAGES_KEPT, lists)}


def files_only_of(names: set[str], files: dict[str, list[str]]) -> set[str]:
    return set().union(*(files[name] for name in names)) - set().union(*(files[name] for name in files.keys() - names))


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def programs(root: Path) -> list[Path]:
    def is_program(path: Path) -> bool:
        if path.is_symlink() or not path.is_file():
            return False
        with open(path, "rb") as content:
            return content.read(4) == b"\x7fELF"
    return [path for path in root.rglob("*") if is_program(path)]


def libraries_of(program: Path) -> set[str]:
    dynamic = subprocess.run(["readelf", "-dW", program], check=True, capture_output=True, text=True).stdout
    return set(re.findall(r"\(NEEDED\).*\[(.+)\]", dynamic))


def main(root: Path) -> None:
    libraries = {path.name for path in root.rglob("*.so*")}
    for file in unused_conda_files(root / PREFIX) | unused_ubuntu_files(root):
        if not (root / file).is_dir():
            remove(root / file)
    for path in [path for part in UNUSED_PARTS_OF_KEPT_PACKAGES for path in root.glob(part)]:
        remove(path)
    kept = programs(root)
    gone = libraries - {path.name for path in root.rglob("*.so*")}
    if missing := {str(path.relative_to(root)): needed for path in kept if (needed := libraries_of(path) & gone)}:
        sys.exit(f"The image would miss libraries: {missing}")
    for program in kept:
        program.chmod(program.stat().st_mode | 0o200)
        subprocess.run(["strip", "--strip-unneeded", program], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

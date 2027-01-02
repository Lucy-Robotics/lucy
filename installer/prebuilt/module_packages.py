"""The modules a prebuilt Lucy adds with `lucy add <name>`, each in a conda package of its own.

    python installer/prebuilt/module_packages.py          write build/prebuilt-recipe/recipe.yaml
    python installer/prebuilt/module_packages.py build    its build script: all the modules at once, no Rust, no panel
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer"))
import module_selection  # noqa: E402

# What colcon needs to build them, beside the package of Lucy. Their other dependencies are only used once they run.
HOST = ["python", "colcon-common-extensions", "cmake <4", "setuptools <80", "ros2-distro-mutex 0.21.*", "ros-jazzy-ros-core",
        "ros-jazzy-cv-bridge", "lucy ==${{ version }}"]
PACKAGED_TYPES = ("addon", "robot", "backend")
RECIPE = ROOT / "build" / "prebuilt-recipe" / "recipe.yaml"
BUILD = "lucy-modules"
SYSTEMS = {"linux": ("linux", "unix"), "darwin": ("osx", "osx-arm64", "unix"), "win32": ("win", "win-64")}


def package_name(module: str) -> str:
    return f"lucy-{module.replace('_', '-')}"


def of_lucy(catalog: dict) -> dict:
    """Without the modules of the user: they are always installed, with what they need."""
    return {**catalog, "modules": [m for m in catalog["modules"] if not m.get("user")]}


def in_lucy(catalog: dict) -> list[str]:
    return module_selection.resolve(module_selection.profile("default", catalog), catalog)


def with_required(module: str, catalog: dict) -> list[str]:
    """The module and those it requires, which the package of Lucy does not hold. Not the firmware of its boards, which
    no package holds: the robot then runs in simulation only."""
    inside = in_lucy(catalog)
    firmware = {m["id"] for m in catalog["modules"] if m["module_type"] in module_selection.FOLLOWERS}
    return [m for m in module_selection.resolve([*inside, module], catalog) if m not in inside and m not in firmware]


def packaged(catalog: dict) -> list[dict]:
    """The modules with ROS code that Lucy does not hold, except Gazebo: it is compiled against its own libraries."""
    by_id = {m["id"]: m for m in catalog["modules"] if m["module_type"] in PACKAGED_TYPES and m["packages"] and m["id"] != "gazebo"}
    inside = in_lucy(catalog)
    return [m for m in by_id.values() if m["id"] not in inside and by_id.keys() >= set(with_required(m["id"], catalog))]


def pixi_dependencies(module: dict) -> list[str]:
    pixi = tomllib.loads((ROOT / module["path"] / "module.toml").read_text(encoding="utf-8")).get("pixi", {})
    tables = [pixi, *(pixi.get("target", {}).get(system, {}) for system in SYSTEMS[sys.platform])]
    return [f"{name} {version}" for table in tables for name, version in table.get("dependencies", {}).items()]


def files(module: dict) -> list[str]:
    """Those of its ROS packages: the clone has the others, and the panel holds every interface."""
    return [glob for name in module["packages"] for glob in
           (f"**/{name}/**", f"**/{name}-*.egg-info/**", f"**/share/ament_index/resource_index/*/{name}")]


def output(module: dict, catalog: dict) -> dict:
    lucy = [package_name(m) for m in with_required(module["id"], catalog) if m != module["id"]]
    return {"package": {"name": package_name(module["id"])},
            "inherit": {"from": BUILD, "run_exports": False},
            "build": {"files": files(module)},
            "requirements": {"run": [*(f"{name} ==${{{{ version }}}}" for name in ("lucy", *lucy)), *pixi_dependencies(module)]},
            "tests": [{"package_contents": {"files": [f"**/share/{name}/package.xml" for name in module["packages"]]}}],
            "about": {"license": "GPL-3.0-only", "summary": module["description"]}}


def recipe(catalog: dict) -> dict:
    # As in recipe.yaml: v0.5.0-dev is 0.5.0dev for conda.
    version = (ROOT / "version.txt").read_text(encoding="utf-8").strip().removeprefix("v").replace("-", "")
    return {"context": {"version": version}, "recipe": {"name": BUILD, "version": "${{ version }}"},
            "source": {"path": "../.."},
            "outputs": [{"staging": {"name": BUILD},
                         "requirements": {"build": ["c-compiler", "cxx-compiler", "ninja"], "host": HOST},
                         "build": {"script": "python installer/prebuilt/module_packages.py build"}},
                        *(output(module, catalog) for module in packaged(catalog))]}


def build(catalog: dict) -> None:
    import build_workspace

    prefix, modules = build_workspace.ros_prefix(), [m["id"] for m in packaged(catalog)]
    build_workspace.unlink_ros_prefix_scripts_from_cache(prefix)
    build_workspace.build_ros_packages(prefix, module_selection.write_colcon_defaults(ROOT, modules, catalog))


def main(*command: str) -> None:
    catalog = module_selection.catalog(ROOT)
    if command == ("build",):
        return build(catalog)
    RECIPE.parent.mkdir(parents=True, exist_ok=True)
    RECIPE.write_text(json.dumps(recipe(catalog), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])

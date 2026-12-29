#!/usr/bin/env python3
"""Build the default modules, lucyd and the control panel into the conda prefix (recipe.yaml runs it).

What is not compiled stays in the clone, which the packages run."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import module_packages  # noqa: E402
import module_selection  # noqa: E402
from host.unlinked_write import write_text_unlinked  # noqa: E402

ROS_PREFIX_SCRIPTS = ("setup.*", "local_setup.*", "_local_setup_util*")


def ros_prefix() -> Path:
    return Path(os.environ["LIBRARY_PREFIX" if sys.platform == "win32" else "PREFIX"])


def unlink_ros_prefix_scripts_from_cache(prefix: Path) -> None:
    """Colcon rewrites these files in place, and they can be hard links into Pixi's shared package cache."""
    for pattern in ROS_PREFIX_SCRIPTS:
        for script in prefix.glob(pattern):
            write_text_unlinked(script, script.read_text(encoding="utf-8"))


def build_ros_packages(prefix: Path, colcon_defaults: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "colcon", "build", "--merge-install", "--install-base", str(prefix),
         "--cmake-args", "-GNinja", "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=OFF", "-Wno-dev"],
        cwd=ROOT, check=True,
        env={**os.environ, "COLCON_DEFAULTS_FILE": str(colcon_defaults), "CARGO_BUILD_JOBS": os.environ["CPU_COUNT"],
             "CARGO_PROFILE_RELEASE_STRIP": "symbols"})


def build_lucyd_programs(prefix: Path) -> None:
    for program in ("lucyd", "lucyctl", "lucy-tui"):
        subprocess.run(["cargo", "install", "--locked", "--no-track", "--root", str(prefix),
                        "--path", f"apps/lucyd/crates/{program}", "--bin", program], cwd=ROOT, check=True)


def build_panel(modules: list[str]) -> None:
    """With the interfaces of the modules `lucy add` offers too: the panel shows those of the installed ones."""
    yarn = shutil.which("yarn")
    for arguments in (["install", "--immutable"], ["build"]):
        subprocess.run([yarn, *arguments], cwd=ROOT / "control_panel", check=True,
                       env={**os.environ, "LUCY_PANEL_MODULES": ",".join(modules)})


def main() -> None:
    prefix = ros_prefix()
    catalog = module_selection.catalog(ROOT)
    module_selection.save(ROOT, module_selection.profile("default", catalog), catalog)
    modules = module_selection.selected(ROOT, catalog)
    with_interface = [*modules, *(m["id"] for m in module_packages.packaged(catalog))]
    colcon_defaults = module_selection.write_colcon_defaults(ROOT, modules, catalog)
    unlink_ros_prefix_scripts_from_cache(prefix)
    build_ros_packages(prefix, colcon_defaults)
    build_lucyd_programs(prefix)
    build_panel(with_interface)
    shutil.copytree(ROOT / "control_panel" / "dist", prefix / "share" / "lucy" / "panel")


if __name__ == "__main__":
    main()

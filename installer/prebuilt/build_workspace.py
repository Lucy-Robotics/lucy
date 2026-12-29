#!/usr/bin/env python3
"""Build the default modules and the control panel into the conda prefix (recipe.yaml runs it)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "installer"))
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


def build_panel() -> None:
    yarn = shutil.which("yarn")
    for arguments in (["install", "--immutable"], ["build"]):
        subprocess.run([yarn, *arguments], cwd=ROOT / "control_panel", check=True,
                       env={**os.environ, "VITE_CAN_ADD_MODULES": "false"})


def install_runtime_files(share: Path) -> None:
    """What activate.sh and activate.bat point to: the panel, lucy_api's route catalog and the DDS scope."""
    shutil.copytree(ROOT / "control_panel" / "dist", share / "panel")
    for name in (module_selection.CATALOG, module_selection.INSTALLED):
        (share / name).parent.mkdir(parents=True)
        shutil.copy2(ROOT / name, share / name)
    for script in ("scripts/dds_env.sh", "scripts/windows_vc_runtime.py", "network_ips.py"):
        shutil.copy2(ROOT / "launcher" / script, share)


def install_unit_files(share: Path, modules: list[str], catalog: dict) -> None:
    """What lucyd reads from a clone: the manifests, the hardware scripts, its USB rules and the robot descriptions."""
    for module in (m for m in catalog["modules"] if m["id"] in modules):
        source, target = ROOT / module["path"], share / module["path"]
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "module.toml", target)
        folders = {"robot": ("config", "description"), "backend": ("scripts", "udev")}.get(module["module_type"], ())
        for folder in filter(lambda name: (source / name).is_dir(), folders):
            shutil.copytree(source / folder, target / folder, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    shutil.copy2(HERE / "control_panel.toml", share / "control_panel" / "module.toml")


def install_activation() -> None:
    """Activation runs these scripts by name: ours last, RoboStack's opens DDS discovery to the subnet."""
    script = HERE / ("activate.bat" if sys.platform == "win32" else "activate.sh")
    folder = Path(os.environ["PREFIX"]) / "etc" / "conda" / "activate.d"
    shutil.copy2(script, folder / f"zz_lucy_{script.name}")


def main() -> None:
    prefix = ros_prefix()
    catalog = module_selection.catalog(ROOT)
    module_selection.save(ROOT, module_selection.profile("default", catalog), catalog)
    modules = module_selection.selected(ROOT, catalog)
    colcon_defaults = module_selection.write_colcon_defaults(ROOT, modules, catalog)
    unlink_ros_prefix_scripts_from_cache(prefix)
    build_ros_packages(prefix, colcon_defaults)
    build_lucyd_programs(prefix)
    build_panel()
    install_runtime_files(prefix / "share" / "lucy")
    install_unit_files(prefix / "share" / "lucy", modules, catalog)
    shutil.copy2(HERE / "lucy_start.py", sysconfig.get_path("purelib"))
    install_activation()


if __name__ == "__main__":
    main()

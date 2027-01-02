# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Environment variables Gazebo needs to render and to find its plugins."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from ament_index_python.packages import get_package_prefix

NVIDIA_EGL_VENDOR = "/usr/share/glvnd/egl_vendor.d/10_nvidia.json"
PLUGIN_PACKAGES = ("gz_ros2_control", "lucy_gazebo_plugins")


def gz_plugin_path(env: Mapping[str, str]) -> str:
    """Plugin path of the environment, then the lib folders of the plugin packages."""
    paths = [env.get("GZ_SIM_SYSTEM_PLUGIN_PATH", "")]
    paths += [
        os.path.join(get_package_prefix(package), "lib") for package in PLUGIN_PACKAGES
    ]
    return os.pathsep.join(path for path in paths if path)


def simulator_env(env: Mapping[str, str], run_dir: Path) -> dict[str, str]:
    """Return ``env`` completed for a headless simulator of the instance ``run_dir``."""
    # EGL rendering without a session needs a writable, private runtime folder.
    runtime_dir = run_dir / "xdg"
    runtime_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = {
        **env,
        "GZ_SIM_SYSTEM_PLUGIN_PATH": gz_plugin_path(env),
        "XDG_RUNTIME_DIR": str(runtime_dir),
    }
    if env.get("LUCY_GPU_MODE", "").lower() in ("jetson", "nvidia"):
        result["__EGL_VENDOR_LIBRARY_FILENAMES"] = NVIDIA_EGL_VENDOR
        result["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"
    return result

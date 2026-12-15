from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable, Iterable, Optional

EGL_VENDOR_DIRS = (
    Path("/etc/glvnd/egl_vendor.d"),
    Path("/usr/share/glvnd/egl_vendor.d"),
    Path("/run/opengl-driver/share/glvnd/egl_vendor.d"),
)
MESA_EGL_INSTALL = {
    "apt-get": ["apt-get", "install", "-y", "libegl-mesa0", "libgl1-mesa-dri"],
    "dnf": ["dnf", "install", "-y", "mesa-libEGL", "mesa-dri-drivers"],
    "pacman": ["pacman", "-S", "--needed", "--noconfirm", "mesa"],
}
MESA_EGL_HINT = ("sudo apt install libegl-mesa0 libgl1-mesa-dri   "
                 "(or: sudo dnf install mesa-libEGL mesa-dri-drivers / sudo pacman -S mesa)")


def has_egl_driver(vendor_dirs: Iterable[Path] = EGL_VENDOR_DIRS) -> bool:
    return any(directory.is_dir() and any(directory.glob("*.json")) for directory in vendor_dirs)


def mesa_egl_install_command(which: Callable = shutil.which) -> Optional[list[str]]:
    return next((command for manager, command in MESA_EGL_INSTALL.items() if which(manager)), None)

import os
from pathlib import Path

_TEGRA_RELEASE = Path("/etc/nv_tegra_release")
_DEVICE_TREE_MODEL = Path("/proc/device-tree/model")


def is_jetson() -> bool:
    """True on NVIDIA Jetson / Tegra hosts (or when LUCY_GPU_MODE forces it)."""
    mode = os.environ.get("LUCY_GPU_MODE", "")
    if mode in ("jetson", "tegra"):
        return True
    if mode in ("0", "false", "no", "off", "disable"):
        return False
    if _TEGRA_RELEASE.is_file():
        return True
    if _DEVICE_TREE_MODEL.is_file():
        try:
            model = _DEVICE_TREE_MODEL.read_text(encoding="utf-8", errors="replace")
            model = model.replace("\0", "").lower()
            return "jetson" in model or "tegra" in model
        except OSError:
            return False
    return False

"""installer/android/install.sh, run with fake Termux commands."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]
import gen_modules  # noqa: E402
import install  # noqa: E402
import module_selection  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for the Termux commands")


def modules_installed(tmp_path, *args, answer=""):
    """The modules that the install.py command run in the Ubuntu container installs."""
    log = tmp_path / "log"
    for name in ("pkg", "proot-distro", "termux-wake-lock", "install", "clang"):
        (tmp_path / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n')
        (tmp_path / name).chmod(0o755)
    script = (ROOT / "android" / "install.sh").read_text().replace("</dev/tty", "")  # The tests have no terminal.
    subprocess.run(["/bin/sh", "-c", script, "sh", *args], input=answer, text=True, check=True, timeout=20,
                   env={"PATH": f"{tmp_path}:/usr/bin:/bin", "PREFIX": str(tmp_path)})
    text = log.read_text()
    options = re.search(r"python3 install\.py (.*)", text).group(1).split()
    cat = module_selection.catalog()
    return module_selection.resolve(install.parse_args(options).modules, cat), "usb_serial_bridge" in text


@pytest.mark.parametrize("args, answer", [(["--hardware"], ""), ([], "y\n")])
def test_a_phone_that_drives_an_arm_gets_the_default_addons_and_hardware_without_a_simulator(tmp_path, args, answer):
    modules, usb_bridge = modules_installed(tmp_path, *args, answer=answer)
    assert usb_bridge and {"control_panel", "emulator", "hardware", "host", "so_arm101_urdf", "poses"} <= set(modules)
    assert not {"mujoco", "gazebo"} & set(modules)


def test_a_phone_that_drives_an_arm_gets_an_addon_later_ticked_by_default(tmp_path, monkeypatch):
    modules = gen_modules.load_manifests(ROOT.parent)
    addon = next(m for m in modules if m["module_type"] == "addon" and not m["default"])
    addon["default"] = True
    cat = json.loads(gen_modules.render_modules_json(modules))
    monkeypatch.setattr(module_selection, "catalog", lambda *_: cat)
    assert addon["id"] in modules_installed(tmp_path, "--hardware")[0]


def test_a_phone_without_an_arm_gets_no_hardware(tmp_path):
    modules, usb_bridge = modules_installed(tmp_path, answer="n\n")
    assert not usb_bridge and "emulator" in modules and "hardware" not in modules

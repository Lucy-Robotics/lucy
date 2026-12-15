import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
sys.path.insert(0, str(ROOT))

import install  # noqa: E402


def test_ci_pins_the_pixi_version_the_installer_installs():
    pins = {
        f"{workflow.name}: {pin}"
        for workflow in (REPO / ".github" / "workflows").glob("*.yml")
        for pin in re.findall(r"pixi-version:\s*(\S+)", workflow.read_text())
    }
    assert pins
    assert all(pin.endswith(f": v{install.PIXI_VERSION}") for pin in pins), pins


def test_lucy_exe_installs_the_same_pixi_version():
    tooling = (REPO / "apps" / "windows" / "Core" / "Tooling.cs").read_text()
    assert f'PixiVersion = "{install.PIXI_VERSION}"' in tooling


def test_the_manual_install_hints_name_the_same_pixi_version():
    for hint in ("launch_lucy.sh", "docs/pixi_setup.md"):
        assert f"PIXI_VERSION={install.PIXI_VERSION} bash" in (REPO / hint).read_text(), hint


def test_the_pixi_install_command_asks_for_the_pinned_version(monkeypatch):
    monkeypatch.setattr(install.shutil, "which", lambda _name: "/usr/bin/curl")
    for platform in ("linux", "darwin", "win32"):
        monkeypatch.setattr(install.sys, "platform", platform)
        assert f"PIXI_VERSION={install.PIXI_VERSION}" in install.pixi_install_command()[-1].replace("'", ""), platform

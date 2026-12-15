import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT))

import install  # noqa: E402

APT = ["apt-get", "install", "-y", "libegl-mesa0", "libgl1-mesa-dri"]


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(install.sys, "platform", "linux")
    monkeypatch.setattr(install.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(install.shutil, "which", lambda tool: f"/usr/bin/{tool}" if tool == "sudo" else None)
    monkeypatch.setattr(install, "mesa_egl_install_command", lambda: list(APT))
    for name in ("CI", "LUCY_MESA_AUTO_INSTALL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def drivers(monkeypatch, *found):
    answers = iter(found)
    monkeypatch.setattr(install, "has_egl_driver", lambda: next(answers))


def recorder(returncode=0):
    commands = []

    def run(command, check=True, cwd=None):
        commands.append(command)
        if check and returncode:
            raise subprocess.CalledProcessError(returncode, command)
        return returncode

    return commands, run


@pytest.mark.parametrize("platform, modules, found", [
    ("win32", ["core", "gazebo"], False),
    ("linux", ["core"], False),
    ("linux", ["core", "gazebo"], True),
])
def test_nothing_is_installed_unless_linux_gazebo_lacks_an_egl_driver(linux, platform, modules, found):
    linux.setattr(install.sys, "platform", platform)
    drivers(linux, found)
    commands, run = recorder()

    assert install.ensure_egl_driver(modules, run, lambda _m: None) is None
    assert commands == []


def test_a_missing_egl_driver_is_installed_with_sudo(linux):
    linux.setenv("LUCY_MESA_AUTO_INSTALL", "1")
    drivers(linux, False, True)
    commands, run = recorder()

    assert install.ensure_egl_driver(["core", "gazebo"], run, lambda _m: None) is None
    assert commands == [["sudo", *APT]]


def test_root_installs_without_sudo(linux):
    linux.setenv("LUCY_MESA_AUTO_INSTALL", "1")
    linux.setattr(install.os, "geteuid", lambda: 0, raising=False)
    drivers(linux, False, True)
    commands, run = recorder()

    install.ensure_egl_driver(["gazebo"], run, lambda _m: None)

    assert commands == [APT]


def test_a_non_interactive_install_warns_with_the_command_to_run(linux):
    linux.setattr(install.sys, "stdin", None)
    drivers(linux, False)
    commands, run = recorder()

    warning = install.ensure_egl_driver(["gazebo"], run, lambda _m: None)

    assert commands == []
    assert "sudo apt install libegl-mesa0 libgl1-mesa-dri" in warning


def test_a_failed_install_warns_with_the_command_to_run(linux):
    linux.setenv("LUCY_MESA_AUTO_INSTALL", "1")
    drivers(linux, False)
    _, run = recorder(returncode=100)

    warning = install.ensure_egl_driver(["gazebo"], run, lambda _m: None)

    assert "exit code 100" in warning and "sudo apt install" in warning


def test_no_sudo_warns_instead_of_installing(linux):
    linux.setattr(install.shutil, "which", lambda _tool: None)
    drivers(linux, False)
    commands, run = recorder()

    assert "sudo is missing" in install.ensure_egl_driver(["gazebo"], run, lambda _m: None)
    assert commands == []

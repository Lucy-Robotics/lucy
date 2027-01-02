import shutil
import subprocess
import sys
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INSTALLER))
import local_environment  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stand-ins for the Termux commands")

MANIFEST = f"[environments]\n{local_environment.END}\n"
INSTALL_PY = """import sys
from pathlib import Path
Path("installed").write_text(" ".join([Path("version").read_text().strip(), *sys.argv[1:]]))
"""


def git(folder, *command):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *command],
                   cwd=folder, check=True)


def release(repo, version):
    (repo / "version").write_text(version)
    (repo / "pixi.toml").write_text(f"{MANIFEST}# {version}\n")
    (repo / "pixi.lock").write_text(version)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", version)


@pytest.fixture
def outdated_phone(tmp_path):
    repo = tmp_path / "github"
    (repo / "installer").mkdir(parents=True)
    shutil.copy(INSTALLER / "local_environment.py", repo / "installer")
    (repo / "install.py").write_text(INSTALL_PY)
    git(repo, "init", "-q")
    release(repo, "old")
    (tmp_path / "home").mkdir()
    git(tmp_path, "clone", "-q", str(repo), "home/lucy")
    release(repo, "new")
    commands = tmp_path / "commands"
    commands.mkdir()
    for name in ("pkg", "termux-wake-lock", "install", "clang", "apt"):
        (commands / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{tmp_path}/log"\n')
    (commands / "proot-distro").write_text('#!/bin/sh\n[ "$1" = login ] || exit 0\nshift 3\nexec "$@"\n')
    for command in commands.iterdir():
        command.chmod(0o755)
    (commands / "python3").symlink_to(sys.executable)
    return tmp_path


def run_installer(outdated_phone, *args, answer=""):
    script = (INSTALLER / "android" / "install.sh").read_text().replace("</dev/tty", "")
    subprocess.run(["/bin/sh", "-c", script, "sh", *args], input=answer, text=True, check=True, timeout=60,
                   env={"PATH": f"{outdated_phone / 'commands'}:/usr/bin:/bin", "PREFIX": str(outdated_phone), "HOME": str(outdated_phone / "home")})
    return (outdated_phone / "home" / "lucy" / "installed").read_text(), "usb_serial_bridge" in (outdated_phone / "log").read_text()


@pytest.mark.parametrize("args, answer, profile, usb_bridge", [
    (["--hardware"], "", "default", True), ([], "y\n", "default", True), ([], "n\n", "minimal", False)])
def test_a_phone_gets_the_default_install_and_the_usb_bridge_only_to_drive_an_arm(outdated_phone, args, answer, profile, usb_bridge):
    assert run_installer(outdated_phone, *args, answer=answer) == (f"new --profile {profile}", usb_bridge)


def test_a_phone_with_a_local_environment_is_updated_before_the_install(outdated_phone):
    clone = outdated_phone / "home" / "lucy"
    local_environment.ensure(clone, ["core", "teleop_gamepad"])
    (clone / "pixi.lock").write_text("relocked")
    assert run_installer(outdated_phone, "--hardware")[0].startswith("new ")


def test_a_phone_without_internet_installs_the_clone_it_has(outdated_phone):
    (outdated_phone / "github").rename(outdated_phone / "offline")
    assert run_installer(outdated_phone, "--hardware")[0] == "old --profile default"

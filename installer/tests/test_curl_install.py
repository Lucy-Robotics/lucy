"""installer/install.sh, run with fake system commands and a git that writes a fake clone."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux and macOS installer")

SCRIPT = Path(__file__).resolve().parents[1] / "install.sh"
REAL_TOOLS = ("sh", "ls", "sed", "cat", "mkdir", "chmod")
FAKE_TOOL = '#!/bin/sh\necho "{name} $*" >> "$LOG"\n'
FAKE_GIT = FAKE_TOOL.format(name="git") + """
if [ "$1" = clone ]; then
  for dir; do :; done
  mkdir -p "$dir/installer" "$dir/.git" && : > "$dir/installer/lucy_cli.py"
fi
"""
FAKE_PYTHON = '#!/bin/sh\necho "python3 $* yes=${LUCY_YES:-} pixi=$LUCY_PIXI_AUTO_UPGRADE tmux=$LUCY_TMUX_AUTO_INSTALL" >> "$LOG"\n'


class Machine:
    def __init__(self, root: Path):
        self.root = root
        self.bin = root / "bin"
        self.bin.mkdir()
        self.log = root / "log"
        self.log.touch()
        for tool in REAL_TOOLS:
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.add("uname", '#!/bin/sh\ncase "$1" in -s) echo Linux;; -m) echo x86_64;; esac\n')
        self.add("id", "#!/bin/sh\necho 1000\n")
        self.add("git", FAKE_GIT)
        self.add("python3", FAKE_PYTHON)
        self.add("curl")

    def add(self, name, text=None):
        path = self.bin / name
        path.unlink(missing_ok=True)
        path.write_text(text or FAKE_TOOL.format(name=name))
        path.chmod(0o755)

    def remove(self, *names):
        for name in names:
            (self.bin / name).unlink()

    def install(self, *args, **env):
        result = subprocess.run(
            ["/bin/sh", "-s", "--", *args], input=SCRIPT.read_text(), text=True, capture_output=True,
            cwd=self.root, timeout=20, env={"PATH": str(self.bin), "LOG": str(self.log), **env})
        return result.returncode, result.stdout + result.stderr, self.log.read_text().splitlines()


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


def test_a_ready_machine_clones_lucy_then_runs_install_py_with_the_arguments(machine):
    code, _, log = machine.install("--profile", "minimal", LUCY_BRANCH="dev")
    assert code == 0
    assert log == ["git clone -b dev https://github.com/Lucy-Robotics/lucy lucy",
                   "python3 install.py --profile minimal yes= pixi=1 tmux=1"]


def test_an_existing_clone_is_updated_and_never_cloned_again(machine):
    machine.install()
    code, out, log = machine.install()
    assert code == 0 and "already in lucy" in out
    assert log[2] == "git -C lucy pull --ff-only" and len(log) == 4


def test_without_a_terminal_a_missing_tool_stops_with_the_command_and_never_runs_sudo(machine):
    machine.remove("git", "python3")
    machine.add("sudo")
    machine.add("apt-get")
    code, out, log = machine.install()
    assert code == 1 and log == []
    assert "sudo apt-get update && sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y git python3" in out and "LUCY_YES=1" in out


def test_on_a_terminal_it_asks_and_no_runs_nothing(machine):
    import pty

    machine.remove("git")
    machine.add("sudo")
    machine.add("dnf")
    pid, terminal = pty.fork()
    if pid == 0:
        os.execve("/bin/sh", ["sh", str(SCRIPT)], {"PATH": str(machine.bin), "LOG": str(machine.log)})
    os.write(terminal, b"n\n")
    out = b""
    try:
        while chunk := os.read(terminal, 1024):
            out += chunk
    except OSError:  # Linux raises EIO once the child has closed the terminal
        pass
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 1
    assert b"sudo dnf install -y git" in out and b"Run it now? [Y/n]" in out
    assert machine.log.read_text() == ""


def test_lucy_yes_installs_the_missing_tools_without_a_password_prompt(machine):
    machine.remove("git")
    machine.add("dnf")
    machine.add("sudo", FAKE_TOOL.format(name="sudo") + "cp_git\n")
    machine.add("cp_git", f"#!/bin/sh\ncat > {machine.bin}/git <<'EOF'\n{FAKE_GIT}EOF\nchmod +x {machine.bin}/git\n")
    code, _, log = machine.install(LUCY_YES="1")
    assert code == 0
    assert log[0] == "sudo -n dnf install -y git" and log[-1].startswith("python3 install.py yes=1")


def test_without_sudo_the_command_is_for_an_administrator(machine):
    machine.remove("git")
    machine.add("apt-get")
    code, out, log = machine.install(LUCY_YES="1")
    assert code == 1 and log == []
    assert "Ask an administrator to run: apt-get update && env DEBIAN_FRONTEND=noninteractive apt-get install -y git" in out


def test_an_unknown_package_manager_names_what_to_install(machine):
    machine.remove("git", "curl")
    code, out, _ = machine.install(LUCY_YES="1")
    assert code == 1 and "install git curl, then run this again" in out


@pytest.mark.parametrize("system, arch, expected", [
    ("Darwin", "x86_64", "Apple Silicon"),
    ("MINGW64_NT-10.0", "x86_64", "Lucy.exe"),
    ("Linux", "armv7l", "not supported"),
])
def test_an_unsupported_machine_is_refused_before_anything_runs(machine, system, arch, expected):
    machine.add("uname", f'#!/bin/sh\ncase "$1" in -s) echo {system};; -m) echo {arch};; esac\n')
    code, out, log = machine.install()
    assert code == 1 and expected in out and log == []


def test_a_truncated_download_runs_nothing(machine):
    text = SCRIPT.read_text()
    result = subprocess.run(["/bin/sh"], input=text[:text.rindex('main "$@"')], text=True, capture_output=True,
                            cwd=machine.root, env={"PATH": str(machine.bin), "LOG": str(machine.log)})
    assert machine.log.read_text() == "" and result.stdout == ""
    assert not (machine.root / "lucy").exists()


def test_a_folder_that_is_not_lucy_is_left_alone(machine):
    (machine.root / "lucy").mkdir()
    (machine.root / "lucy" / "mine.txt").write_text("keep")
    machine.add("git", "#!/bin/sh\necho 'destination path already exists' >&2\nexit 128\n")
    code, _, log = machine.install()
    assert code == 128 and log == []
    assert os.listdir(machine.root / "lucy") == ["mine.txt"]

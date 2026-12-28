"""installer/install.sh, run with fake system commands and a git that writes a fake clone."""

import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux and macOS installer")

SCRIPT = Path(__file__).resolve().parents[1] / "install.sh"
REAL_TOOLS = ("sh", "ls", "sed", "cat", "mkdir", "chmod", "cp", "rm", "tar", "gzip", "grep", "mv", "rmdir", "basename", "sort", "head", "mktemp")
FAKE_TOOL = '#!/bin/sh\necho "{name} $*" >> "$LOG"\n'
FAKE_GIT = FAKE_TOOL.format(name="git") + """
if [ "$1" = clone ]; then
  for dir; do :; done
  mkdir -p "$dir/installer" "$dir/.git" && : > "$dir/installer/lucy_cli.py"
fi
"""
FAKE_PYTHON = '#!/bin/sh\necho "python3 $* yes=${LUCY_YES:-} pixi=$LUCY_PIXI_AUTO_UPGRADE tmux=$LUCY_TMUX_AUTO_INSTALL" >> "$LOG"\n'
FAKE_PIXI = '#!/bin/sh\n[ "$1" = --version ] && echo "pixi {version}" && exit\ncase "$*" in *running_lucy.py*) echo "${{STATE-stopped}}"; exit;; esac\necho "pixi $*" >> "$LOG"\n'
FAKE_CURL = FAKE_TOOL.format(name="curl") + """
case "$*" in *" -o "*) [ -f "$ARCHIVE" ] || exit 22; for out; do :; done; cp "$ARCHIVE" "$out";; esac
"""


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
        self.add("curl", FAKE_CURL)
        self.add("pixi", FAKE_PIXI.format(version="0.100.0"))
        self.add("bash")
        self.archive = root / "release.tar.gz"
        with tarfile.open(self.archive, "w:gz") as archive:
            archive.add(SCRIPT.parent / "prebuilt" / "workspace.toml", "pixi.toml")
            for name in ("pixi.lock", "lucy"):
                archive.addfile(tarfile.TarInfo(name))

    def add(self, name, text=None):
        path = self.bin / name
        path.unlink(missing_ok=True)
        path.write_text(text or FAKE_TOOL.format(name=name))
        path.chmod(0o755)

    def remove(self, *names):
        for name in names:
            (self.bin / name).unlink()

    def develop(self, *args, **env):
        return self.install("--dev", *args, **env)

    def install(self, *args, **env):
        result = subprocess.run(
            ["/bin/sh", "-s", "--", *args], input=SCRIPT.read_text(), text=True, capture_output=True,
            cwd=self.root, timeout=20, env={"PATH": str(self.bin), "LOG": str(self.log), "HOME": str(self.root), "ARCHIVE": str(self.archive), **env})
        return result.returncode, result.stdout + result.stderr, self.log.read_text().splitlines()


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


RELEASE = "https://github.com/Lucy-Robotics/lucy/releases/latest/download/lucy-prebuilt.tar.gz"
DOWNLOAD = [f"curl -fsSL {RELEASE} -o .download/archive", "pixi install --locked"]


def test_by_default_it_installs_the_prebuilt_lucy_without_git_or_python(machine):
    machine.remove("git", "python3")
    code, out, log = machine.install()
    assert code == 0 and f"installed in {machine.root}/lucy" in out
    assert log == DOWNLOAD
    assert sorted(os.listdir(machine.root / "lucy")) == ["lucy", "pixi.lock", "pixi.toml"]


@pytest.mark.parametrize("folder", ["lucy", "l'été $HOME `id` \"x\" \\"])
def test_the_lucy_command_starts_the_installed_lucy_from_any_folder(machine, folder):
    assert machine.install(LUCY_DIR=folder)[0] == 0
    installed = machine.root / folder / "lucy"
    installed.write_text('#!/bin/sh\necho "started $*"\n')
    installed.chmod(0o755)
    command = [str(machine.root / ".local" / "bin" / "lucy"), "allow-usb", "a b"]
    assert subprocess.run(command, cwd="/", capture_output=True, text=True, check=True).stdout == "started allow-usb a b\n"


@pytest.mark.parametrize("shell, startup_file", [("/bin/bash", ".bashrc"), ("/usr/bin/zsh", ".zshrc"), ("/usr/bin/fish", None)])
def test_the_folder_of_the_lucy_command_is_added_once_to_the_path(machine, shell, startup_file):
    commands = machine.root / ".local" / "bin"
    for _ in range(2):
        code, out, _ = machine.install(SHELL=shell)
        assert code == 0
    if startup_file is None:
        assert f"To start it: {commands}/lucy" in out and not list(machine.root.glob(".*rc"))
        return
    assert "To start it: lucy, in a new terminal" in out
    assert (machine.root / startup_file).read_text().count(f'export PATH="{commands}:$PATH"') == 1


def test_a_terminal_that_finds_lucy_needs_no_change(machine):
    _, out, _ = machine.install(SHELL="/bin/bash", LUCY_BIN_DIR=str(machine.bin))
    assert "To start it: lucy\n" in out and not (machine.root / ".bashrc").exists()


@pytest.mark.parametrize("system, machine_type, is_told", [("Linux", "aarch64", True), ("Darwin", "arm64", False)])
def test_only_linux_is_told_about_the_usb_port_of_a_real_arm(machine, system, machine_type, is_told):
    machine.add("uname", f'#!/bin/sh\ncase "$1" in -s) echo {system};; -m) echo {machine_type};; esac\n')
    machine.add("xcode-select")
    code, out, log = machine.install()
    assert code == 0 and ("lucy allow-usb" in out) == is_told
    # macOS checks each new program at its first start.
    assert ("warm_up.py" in log[-1]) != is_told


@pytest.mark.parametrize("found", [None, "0.84.9", "0.9.0"])
def test_pixi_is_installed_when_missing_or_too_old(machine, found):
    machine.remove("pixi")
    if found:
        machine.add("pixi", f"#!/bin/sh\necho pixi {found}\n")
    home = machine.root / ".pixi" / "bin"
    machine.add("bash", f"#!/bin/sh\nmkdir -p {home}\ncp {machine.bin}/tool {home}/pixi\n")
    machine.add("tool", FAKE_PIXI.format(version="0.86.0"))
    code, _, log = machine.install()
    assert code == 0 and log == [DOWNLOAD[0], "curl -fsSL https://pixi.sh/install.sh", DOWNLOAD[1]]


def test_an_update_keeps_the_files_of_the_user(machine):
    machine.install()
    (machine.root / "lucy" / "modules").mkdir()
    code, _, log = machine.install()
    assert code == 0 and log == DOWNLOAD * 2
    assert (machine.root / "lucy" / "modules").is_dir()


def test_an_update_adds_again_the_modules_it_replaced(machine):
    machine.install()
    manifest = machine.root / "lucy" / "pixi.toml"
    fresh = manifest.read_text()
    picked = 'default = { features = ["robocar_urdf", "ros_gui"], solve-group = "lucy" }'
    manifest.write_text(fresh.replace('default = { solve-group = "lucy" }', picked))
    assert picked in manifest.read_text()
    with tarfile.open(machine.archive, "w:gz") as archive:
        archive.add(SCRIPT.parent / "prebuilt" / "workspace.toml", "pixi.toml")
        archive.addfile(tarfile.TarInfo("pixi.lock"))
        launcher = machine.root / "launcher"
        launcher.write_text('#!/bin/sh\necho "lucy $*" >> "$LOG"\n')
        launcher.chmod(0o755)
        archive.add(launcher, "lucy")
    code, _, log = machine.install()
    assert code == 0 and log[-1] == "lucy add robocar_urdf ros_gui"


def test_a_failed_download_installs_nothing(machine):
    code, out, log = machine.install(ARCHIVE="/missing")
    assert code == 1 and "could not download" in out and len(log) == 1


@pytest.mark.parametrize("is_update", [False, True])
@pytest.mark.parametrize("curl_code", [18, 0])
def test_a_download_cut_midway_changes_nothing_and_the_same_command_works_again(machine, is_update, curl_code):
    if is_update:
        machine.install()
    lucy = machine.root / "lucy"
    before = {file.name: file.read_bytes() for file in lucy.glob("*")}
    half = machine.root / "half"
    half.write_bytes(machine.archive.read_bytes()[:-40])
    machine.add("curl", f'#!/bin/sh\nfor out; do :; done\ncp {half} "$out"\nexit {curl_code}\n')
    code, out, _ = machine.install()
    assert code == 1 and "could not download" in out
    assert {file.name: file.read_bytes() for file in lucy.iterdir()} == before
    machine.add("curl", FAKE_CURL)
    (lucy / ".download").mkdir()
    assert machine.install()[0] == 0


@pytest.mark.parametrize("file, reason", [("install.py", "is a clone"), ("mine.txt", "holds other files")])
def test_the_prebuilt_lucy_never_lands_in_a_folder_that_is_not_its_own(machine, file, reason):
    (machine.root / "lucy").mkdir()
    (machine.root / "lucy" / file).touch()
    code, out, log = machine.install()
    assert code == 1 and reason in out and log == []


def test_another_pixi_project_is_left_alone(machine):
    project = machine.root / "lucy"
    project.mkdir()
    (project / "pixi.toml").write_text('[workspace]\nname = "lucy"\n')
    (project / "pixi.lock").touch()
    code, out, log = machine.install()
    assert code == 1 and "holds other files" in out and log == []


def test_an_unknown_argument_is_refused(machine):
    code, out, log = machine.install("--profile", "minimal")
    assert code == 1 and "--dev" in out and log == []


def test_dev_clones_lucy_then_runs_install_py_with_the_arguments(machine):
    code, _, log = machine.develop("--profile", "minimal", LUCY_BRANCH="dev")
    assert code == 0
    assert log == ["git clone -b dev https://github.com/Lucy-Robotics/lucy lucy",
                   "python3 install.py --profile minimal yes= pixi=1 tmux=1"]


CLONE = "git clone https://github.com/Lucy-Robotics/lucy "


def test_dev_replaces_the_prebuilt_lucy_and_keeps_the_modules_of_the_user(machine):
    machine.install()
    lucy = machine.root / "lucy"
    manifest = (lucy / "pixi.toml").read_text()
    (lucy / "pixi.toml").write_text(manifest.replace("default = { ", 'default = { features = ["robocar_urdf", "navigation"], '))
    (lucy / ".pixi").mkdir()
    program = lucy / "modules" / "addons" / "my_wave" / "program.py"
    program.parent.mkdir(parents=True)
    program.write_text("mine")
    code, out, log = machine.develop("--plain")
    assert code == 0, out
    assert log[-2].startswith(f"{CLONE}{lucy}.")
    assert log[-1] == "python3 install.py --profile default --modules robocar_urdf,navigation --plain yes= pixi=1 tmux=1"
    assert program.read_text() == "mine" and (lucy / ".git").is_dir() and (lucy / "installer" / "lucy_cli.py").is_file()
    assert not (lucy / ".pixi").exists() and not (lucy / "pixi.lock").exists()
    assert [path.name for path in machine.root.glob("lucy*")] == ["lucy"]


@pytest.mark.parametrize("problem, message", [
    ("no internet", ""), ("running", "run 'lucy stop'"), ("no answer", "could not check"), ("old folder", "lucy.old is in the way")])
def test_the_prebuilt_lucy_stays_when_dev_cannot_replace_it(machine, problem, message):
    machine.install()
    lucy = machine.root / "lucy"
    before = sorted(os.listdir(lucy))
    if problem == "no internet":
        machine.add("git", '#!/bin/sh\nfor dir; do :; done\n: > "$dir/half"\nexit 128\n')
    if problem == "old folder":
        (machine.root / "lucy.old").mkdir()
    folders = sorted(machine.root.glob("lucy*"))
    code, out, log = machine.develop(STATE={"running": "running", "no answer": ""}.get(problem, "stopped"))
    assert code != 0 and message in out and sorted(os.listdir(lucy)) == before
    assert sorted(machine.root.glob("lucy*")) == folders and not any(line.startswith("python3") for line in log)


def test_dev_never_deletes_the_other_files_of_the_folder(machine):
    machine.install()
    (machine.root / "lucy" / "notes.txt").write_text("mine")
    beside = machine.root / "lucy.source" / "notes.txt"
    beside.parent.mkdir()
    beside.write_text("mine")
    code, out, _ = machine.develop()
    assert code == 0 and f"Your other files are in {machine.root}/lucy.old." in out
    assert os.listdir(machine.root / "lucy.old") == ["notes.txt"] and beside.read_text() == "mine"


def test_an_existing_clone_is_updated_and_never_cloned_again(machine):
    machine.develop()
    code, out, log = machine.develop()
    assert code == 0 and "already in lucy" in out
    assert log[2] == "git -C lucy pull --ff-only" and len(log) == 4


def test_without_a_terminal_a_missing_tool_stops_with_the_command_and_never_runs_sudo(machine):
    machine.remove("git", "python3")
    machine.add("sudo")
    machine.add("apt-get")
    code, out, log = machine.develop()
    assert code == 1 and log == []
    assert "sudo apt-get update && sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y git python3" in out and "LUCY_YES=1" in out


def test_on_a_terminal_it_asks_and_no_runs_nothing(machine):
    import pty

    machine.remove("git")
    machine.add("sudo")
    machine.add("dnf")
    pid, terminal = pty.fork()
    if pid == 0:
        os.execve("/bin/sh", ["sh", str(SCRIPT), "--dev"], {"PATH": str(machine.bin), "LOG": str(machine.log)})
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
    code, _, log = machine.develop(LUCY_YES="1")
    assert code == 0
    assert log[0] == "sudo -n dnf install -y git" and log[-1].startswith("python3 install.py yes=1")


def test_without_sudo_the_command_is_for_an_administrator(machine):
    machine.remove("git")
    machine.add("apt-get")
    code, out, log = machine.develop(LUCY_YES="1")
    assert code == 1 and log == []
    assert "Ask an administrator to run: apt-get update && env DEBIAN_FRONTEND=noninteractive apt-get install -y git" in out


def test_an_unknown_package_manager_names_what_to_install(machine):
    machine.remove("git", "curl")
    code, out, _ = machine.develop(LUCY_YES="1")
    assert code == 1 and "install git curl, then run this again" in out


@pytest.mark.parametrize("system, arch, expected", [
    ("Darwin", "x86_64", "Apple Silicon"),
    ("MINGW64_NT-10.0", "x86_64", "Lucy.exe"),
    ("Linux", "armv7l", "not supported"),
])
def test_an_unsupported_machine_is_refused_before_anything_runs(machine, system, arch, expected):
    machine.add("uname", f'#!/bin/sh\ncase "$1" in -s) echo {system};; -m) echo {arch};; esac\n')
    code, out, log = machine.develop()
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
    code, _, log = machine.develop()
    assert code == 128 and log == []
    assert os.listdir(machine.root / "lucy") == ["mine.txt"]

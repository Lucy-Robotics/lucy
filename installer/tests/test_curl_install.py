"""installer/install.sh, run with fake system commands and a git that writes a fake clone."""

import os
import re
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
# Its git puts the sources of Lucy in the folder that -C names.
FAKE_PIXI = """#!/bin/sh
[ "$1" = --version ] && echo "pixi {version}" && exit
echo "pixi $*" >> "$LOG"
case "$*" in
  *" fetch "*) [ -z "$NO_GITHUB" ] || exit 128;;
  *" reset "*)
    mkdir -p "$6/installer" "$6/.git" && : > "$6/installer/lucy_cli.py"
    printf '#!/bin/sh\\necho "lucy $*" >> "$LOG"\\necho "started $*"\\n' > "$6/lucy" && chmod +x "$6/lucy";;
esac
"""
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
            archive.addfile(tarfile.TarInfo("pixi.lock"))
            commit = root / "commit"
            commit.write_text("abc123\n")
            archive.add(commit, "commit")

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
            cwd=self.root, timeout=20, env={"PATH": str(self.bin), "LOG": str(self.log), "HOME": str(self.root), "ARCHIVE": str(self.archive), "NO_GITHUB": "", "LANG": "en_US.UTF-8", **env})
        log = re.sub(r"/lucy\.\w{6}\b", "/lucy.tmp", self.log.read_text())
        return result.returncode, result.stdout + result.stderr, log.splitlines()


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


RELEASE = "https://github.com/Lucy-Robotics/lucy/releases/latest/download/lucy-prebuilt.tar.gz"


COMPLETION = "pixi run --quiet --locked --manifest-path .lucy/packages/pixi.toml python installer/shell_startup.py"


def steps(machine):
    """What an install runs: the packages, the commit they were built from, then the modules."""
    folder = f"{machine.root}/lucy.tmp"
    git = f"pixi exec --spec git git -C {folder} "
    return [f"curl -fsSL {RELEASE} -o {folder}/.lucy/packages/archive",
            f"{git}init --quiet --initial-branch master",
            f"{git}remote add origin https://github.com/Lucy-Robotics/lucy",
            f"{git}config branch.master.remote origin",
            f"{git}config branch.master.merge refs/heads/master",
            f"{git}fetch --quiet --depth 1 origin abc123:refs/remotes/release/packages",
            f"{git}reset --quiet --hard FETCH_HEAD",
            "pixi install --locked --manifest-path .lucy/packages/pixi.toml",
            "lucy install", COMPLETION]


def test_by_default_it_clones_lucy_with_its_packages_without_git_or_python(machine):
    machine.remove("git", "python3")
    code, out, log = machine.install()
    assert code == 0 and f"installed in {machine.root}/lucy" in out, out
    assert log == steps(machine)
    assert sorted(os.listdir(machine.root / "lucy" / ".lucy" / "packages")) == ["commit", "pixi.lock", "pixi.toml"]
    assert [path.name for path in machine.root.glob("lucy*")] == ["lucy"]


@pytest.mark.parametrize("folder", ["lucy", "l'été $HOME `id` \"x\" \\"])
def test_the_lucy_command_starts_the_installed_lucy_from_any_folder(machine, folder):
    assert machine.install(LUCY_DIR=folder)[0] == 0
    command = [str(machine.root / ".local" / "bin" / "lucy"), "allow-usb", "a b"]
    assert subprocess.run(command, cwd="/", env={"PATH": str(machine.bin), "LOG": str(machine.log)}, capture_output=True, text=True, check=True).stdout == "started allow-usb a b\n"


@pytest.mark.parametrize("shell, startup_file", [("/bin/bash", ".bashrc"), ("/usr/bin/zsh", ".zshrc"), ("/usr/bin/fish", None)])
def test_the_folder_of_the_lucy_command_is_added_once_to_the_path(machine, shell, startup_file):
    commands = machine.root / ".local" / "bin"
    for folder in ("lucy", "other"):
        code, out, _ = machine.install(SHELL=shell, LUCY_DIR=folder)
        assert code == 0
    if startup_file is None:
        assert f"To start it: {commands}/lucy" in out and not list(machine.root.glob(".*rc"))
        return
    assert "To start it: lucy in a new terminal\n" in out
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
    assert ("warm_up.py" in log[-2]) != is_told


@pytest.mark.parametrize("found", [None, "0.84.9", "0.9.0"])
def test_pixi_is_installed_when_missing_or_too_old(machine, found):
    machine.remove("pixi")
    if found:
        machine.add("pixi", f"#!/bin/sh\necho pixi {found}\n")
    home = machine.root / ".pixi" / "bin"
    machine.add("bash", f"#!/bin/sh\nmkdir -p {home}\ncp {machine.bin}/tool {home}/pixi\n")
    machine.add("tool", FAKE_PIXI.format(version="0.86.0"))
    code, _, log = machine.install()
    first, *others = steps(machine)
    assert code == 0 and log == [first, "curl -fsSL https://pixi.sh/install.sh", *others]


def test_run_again_it_updates_lucy_and_keeps_the_files_of_the_user(machine):
    machine.install()
    (machine.root / "lucy" / "mine.txt").touch()
    code, _, log = machine.install()
    assert code == 0 and log == [*steps(machine), steps(machine)[-3], "lucy update", COMPLETION]
    assert (machine.root / "lucy" / "mine.txt").is_file()


def test_a_failed_download_installs_nothing(machine):
    code, out, log = machine.install(ARCHIVE="/missing")
    assert code == 1 and "could not download" in out and len(log) == 1


@pytest.mark.parametrize("problem", ["curl fails", "curl stops midway", "no GitHub"])
def test_an_install_cut_midway_leaves_nothing_and_the_same_command_works_again(machine, problem):
    if problem != "no GitHub":
        half = machine.root / "half"
        half.write_bytes(machine.archive.read_bytes()[:-40])
        machine.add("curl", f'#!/bin/sh\nfor out; do :; done\ncp {half} "$out"\nexit {18 if problem == "curl fails" else 0}\n')
    code, out, _ = machine.install(NO_GITHUB="1" if problem == "no GitHub" else "")
    assert code != 0 and (problem == "no GitHub" or "could not download" in out)
    assert [path.name for path in machine.root.glob("lucy*")] == ["lucy"] and not os.listdir(machine.root / "lucy")
    machine.add("curl", FAKE_CURL)
    assert machine.install()[0] == 0


@pytest.mark.parametrize("file, reason", [("installer/lucy_cli.py", "run 'lucy update'"), ("mine.txt", "holds other files")])
def test_it_never_lands_in_a_folder_that_holds_something(machine, file, reason):
    path = machine.root / "lucy" / file
    path.parent.mkdir(parents=True)
    path.touch()
    code, out, log = machine.install()
    assert code == 1 and reason in out and log == [] and path.is_file()


def test_an_unknown_argument_is_refused(machine):
    code, out, log = machine.install("--profile", "minimal")
    assert code == 1 and "--dev" in out and log == []


def test_dev_clones_lucy_then_runs_install_py_with_the_arguments(machine):
    code, _, log = machine.develop("--profile", "minimal", LUCY_BRANCH="dev")
    assert code == 0
    assert log == ["git clone -b dev https://github.com/Lucy-Robotics/lucy lucy",
                   "python3 install.py --profile minimal yes= pixi=1 tmux=1"]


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

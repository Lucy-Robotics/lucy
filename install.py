#!/usr/bin/env python3
"""Lucy setup: install RoboStack deps via Pixi, colcon build, build the control panel.

Single cross-platform implementation behind the Windows launcher and the
Keep behaviour changes here so no
platform drifts from the others. Run it from a clone of the lucy repo; Update in
Lucy.py and Lucy.exe runs `git pull --ff-only` first.

Usage:
    python install.py                  pixi install + build
    python install.py --update         same as above
    python install.py --repair         wipe build/install/log, re-lock Pixi, rebuild
    python install.py --build-only     build only: no disk check, pixi install or warm-up
    python install.py --skip-build     pixi install only (CI)
    python install.py --modules gazebo,teleop_hand
                                                 install only these modules (and core), no prompt

The choice is saved in .lucy/config.json, what it resolves to in .lucy/installed.json, and
later runs keep it; a clone without them has every module (installer/modules.json lists them).

Optional .env (repo root): DEV=true is developer mode (dev panel, no production panel build).

Pixi must be >= LUCY_PIXI_MIN_VERSION (default 0.85.0); when it is missing or too
old install.py offers to run the official installer. LUCY_PIXI_AUTO_UPGRADE=1
skips the prompt, LUCY_SKIP_PIXI_UPGRADE=1 fails instead.

On Linux/macOS a missing tmux (needed by launch_lucy.sh) is installed with
`pixi global install tmux`; an existing tmux is never replaced.
LUCY_TMUX_AUTO_INSTALL=1 skips the prompt, LUCY_SKIP_TMUX_INSTALL=1 only warns.

LUCY_YES=1 answers yes to every prompt, sudo included. Without a terminal and without it,
the install stops at the first missing tool it would have asked about.

The install stops first when the disk lacks the space it needs (installer/host/disk_space.py);
LUCY_SKIP_DISK_CHECK=1 skips that check.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

sys.path.append(str(Path(__file__).resolve().parent / "installer"))
from host.avr_toolchain import avr_toolchain_warning  # noqa: E402
from host.disk_space import disk_space_help, disk_space_shortfalls  # noqa: E402
from host.egl_driver import MESA_EGL_HINT, has_egl_driver, mesa_egl_install_command  # noqa: E402
from host.interpreter import UnusablePythonError, use_real_interpreter  # noqa: E402
from host.system_ros import drop_system_ros, system_ros_notice  # noqa: E402
from host.unlinked_write import write_text_unlinked  # noqa: E402
from macos import linker as macos_linker  # noqa: E402
from legacy_config import move_legacy_config  # noqa: E402
import module_selection  # noqa: E402
from workspace_overlay import built_in_another_env, drop_foreign_overlay, note_build_env  # noqa: E402
from lanes import Lanes, io_task, shared_io  # noqa: E402
from progress import Progress  # noqa: E402
from tasks import Task, run_graph  # noqa: E402
import local_environment  # noqa: E402

ROOT = Path(__file__).resolve().parent  # repo root: pixi.toml, .env, build/install/log

MIN_PIXI_VERSION = "0.85.0"
PIXI_VERSION = "0.86.0"
BUILD_ARTIFACT_DIRS = ("build", "install", "log")

PIXI_INSTALL_URL_POSIX = "https://pixi.sh/install.sh"
PIXI_INSTALL_URL_WINDOWS = "https://pixi.sh/install.ps1"

REQUIREMENT_DOCS = {
    "python": ("Python 3", "https://www.python.org/downloads/"),
    "git": ("Git", "https://git-scm.com/downloads"),
    "pixi": ("Pixi", "https://pixi.prefix.dev/latest/installation/"),
    "tmux": ("tmux", "https://github.com/tmux/tmux/wiki/Installing"),
    "mesa": ("Mesa EGL driver", "https://docs.mesa3d.org/install.html"),
    "msvc": ("Visual Studio Build Tools (Desktop development with C++)",
             "https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio-2022"),
    "workspace-path": ("Workspace path without spaces", ""),
    "macos-sdk": ("macOS SDK the Pixi linker can read", ""),
    "disk-space": ("Free disk space", ""),
    "host-python": ("Python interpreter", ""),
    "nix-ld": (" REQUIREMENT, MANUAL ACTION REQUIRED:\nPlease enable `programs.nix-ld.enable = true;` in your NixOS configuration and rebuild your system before continuing. See README.md for details."),
}

InstallMode = str  # "install" | "update" | "repair" | "build-only"

Log = Callable[[str], None]


class PrerequisiteError(Exception):
    """Raised when required prerequisites are missing."""

    def __init__(self, issues: list[dict]):
        self.issues = issues
        super().__init__("\n".join(format_issue(i) for i in issues))


class NixLdError(Exception):
    """Raised when nix-ld is not enabled in a NixOS environment."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def requirement_issue(req_id: str, detail: str) -> dict:
    name, url = REQUIREMENT_DOCS[req_id]
    return {"id": req_id, "name": name, "url": url, "detail": detail}


def format_issue(issue: dict) -> str:
    if issue.get("url"):
        if issue.get("detail"):
            return f"{issue['name']}: {issue['detail']} ({issue['url']})"
        return f"Missing {issue['name']}. Install it: {issue['url']}"
    return f"{issue['name']}: {issue.get('detail', '')}"


def fail(req_id: str, detail: str):
    """
    Raise a PrerequisiteError for a single missing requirement, with a formatted message.

    Ensure the requirement ID is in REQUIREMENT_DOCS, and provide a detail message explaining the issue.
    """
    raise PrerequisiteError([requirement_issue(req_id, detail)])


# --- shell helpers -----------------------------------------------------------


def env_flag(name: str, env: Optional[dict] = None) -> bool:
    source = os.environ if env is None else env
    return str(source.get(name, "")).strip().lower() in ("1", "true", "yes")


def default_run_command(command: list[str], check: bool = True, cwd: Optional[str] = None) -> int:
    print(f"--- Running: {' '.join(command)} ---", flush=True)
    code = subprocess.run(command, cwd=cwd, check=False).returncode
    if check and code != 0:
        raise subprocess.CalledProcessError(code, command)
    return code


def run_quiet(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def command_ok(cmd: list[str]) -> bool:
    try:
        return run_quiet(cmd).returncode == 0
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False


def clean_str(value) -> str:
    return str(value or "").strip().strip("\r\n")


def safe_rmtree(path: Path | str) -> None:
    path = Path(path)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink()


def load_dotenv(root: Path, env: Optional[dict] = None) -> dict:
    """Load <root>/.env without overriding real environment variables."""
    target = os.environ if env is None else env
    path = Path(root) / ".env"
    if not path.is_file():
        return target

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().removeprefix("export ").strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key, value = key.strip(), value.strip().strip("\r")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in target:
            target[key] = value
    return target


# --- prerequisites -----------------------------------------------------------


def git_available() -> bool:
    return command_ok(["git", "--version"])


def python_available() -> bool:
    return command_ok([sys.executable, "--version"])


def pixi_available() -> bool:
    return shutil.which("pixi") is not None


def pixi_version() -> str:
    if not pixi_available():
        return ""
    try:
        result = run_quiet(["pixi", "--version"])
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return ""
    parts = result.stdout.strip().split() if result.returncode == 0 else []
    return parts[1] if len(parts) >= 2 else ""


def version_at_least(version: str, minimum: str) -> bool:
    def parse(v: str) -> list[int]:
        out = []
        for piece in v.split("."):
            if not piece.isdigit():
                break
            out.append(int(piece))
        return out

    cur, minv = parse(version), parse(minimum)
    for i in range(max(len(cur), len(minv))):
        c, m = (cur[i] if i < len(cur) else 0), (minv[i] if i < len(minv) else 0)
        if c != m:
            return c > m
    return True


def min_pixi_version() -> str:
    return os.environ.get("LUCY_PIXI_MIN_VERSION", MIN_PIXI_VERSION)


def pixi_version_ok() -> bool:
    version = pixi_version()
    return bool(version) and version_at_least(version, min_pixi_version())


def git_identity_warnings() -> list[str]:
    return [
        f"Git {key} is not set (needed only if you commit changes)."
        for key in ("user.name", "user.email")
        if not run_quiet(["git", "config", "--global", key]).stdout.strip()
    ]


def workspace_path_issue(project_root: Path | str) -> Optional[dict]:
    """Console-script shims pass the interpreter path to CreateProcess unquoted,
    so every entry point in the Pixi env fails from a path containing a space."""
    path = Path(project_root).resolve()
    if sys.platform != "win32" or " " not in str(path):
        return None
    return requirement_issue(
        "workspace-path",
        f"'{path}' contains a space. Pixi console scripts (colcon, pytest, ROS 2 nodes) "
        "cannot run from such a path on Windows. Move the workspace somewhere like "
        "%LOCALAPPDATA%\\Programs\\Lucy.",
    )


VC_TOOLS_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"


def find_vcvars() -> Optional[Path]:
    """Locate vcvars64.bat for the newest VS install carrying the C++ toolchain."""
    if sys.platform != "win32":
        return None
    program_files = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles", "")
    vswhere = Path(program_files) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return None

    found = run_quiet([
        str(vswhere), "-latest", "-products", "*",
        "-requires", VC_TOOLS_COMPONENT,
        "-property", "installationPath", "-format", "value",
    ]).stdout.strip().splitlines()
    if not found:
        return None
    vcvars = Path(found[0]) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    return vcvars if vcvars.is_file() else None


def msvc_environment() -> Optional[dict]:
    """Environment as vcvars64.bat leaves it, so colcon can find cl.exe.

    Harvesting `set` after vcvars saves anyone having to open a VS shell.
    """
    vcvars = find_vcvars()
    if vcvars is None:
        return None
    # vcvars must be its own argument: folded into one string, list2cmdline re-quotes
    # the spaces in its path and cmd cannot find it.
    result = run_quiet(["cmd", "/c", str(vcvars), "&&", "set"], timeout=120)
    if result.returncode != 0:
        return None
    env = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    return env or None


def msvc_available() -> bool:
    """Whether a usable C++ toolchain is already present.

    cl.exe on PATH means we are inside a developer prompt and need nothing more;
    otherwise vcvars is what lets us construct that environment ourselves.
    """
    if sys.platform != "win32":
        return False
    return shutil.which("cl") is not None or find_vcvars() is not None


def msvc_issue() -> Optional[dict]:
    if sys.platform != "win32" or msvc_available():
        return None
    return requirement_issue(
        "msvc",
        "cl.exe not found. ROS 2 C++ packages need the MSVC toolchain; install the "
        "Build Tools with the 'Desktop development with C++' workload.",
    )


def check_prerequisites(
    developer: bool = False,
    require_python: bool = False,
    project_root: Path | str | None = None,
    require_build_tools: bool = False,
) -> tuple[list[dict], list[str]]:
    """Return (blocking_issues, warnings)."""
    prepend_pixi_to_path()
    issues, warnings = [], []

    if require_python and not python_available():
        issues.append(requirement_issue("python", "python not found"))

    if not pixi_available():
        issues.append(requirement_issue("pixi", "pixi not found in PATH"))
    elif not pixi_version_ok():
        issues.append(requirement_issue(
            "pixi", f"pixi must be >= {min_pixi_version()} for multi-platform lock support"
        ))

    if not git_available():
        issue = requirement_issue("git", "git not found in PATH")
        if developer:
            issues.append(issue)
        else:
            warnings.append(f"{issue['name']} not found; Update needs it: {issue['url']}")
    elif developer:
        warnings.extend(git_identity_warnings())

    optional_checks = [workspace_path_issue(project_root) if project_root else None,
                       msvc_issue() if require_build_tools else None]
    issues.extend(issue for issue in optional_checks if issue)

    return issues, warnings


def print_prerequisite_report(issues: list[dict], warnings: list[str]) -> None:
    for issue in issues:
        print(f"ERROR: {format_issue(issue)}")
        if issue.get("detail"):
            print(f"       {issue['detail']}")
    for msg in warnings:
        print(f"WARNING: {msg}")


def require_prerequisites(
    developer: bool = False,
    require_python: bool = False,
    project_root: Path | str | None = None,
    require_build_tools: bool = False,
) -> None:
    issues, warnings = check_prerequisites(
        developer, require_python, project_root, require_build_tools
    )
    print_prerequisite_report(issues, warnings)
    if issues:
        raise PrerequisiteError(issues)


# --- pixi bootstrap ----------------------------------------------------------


def pixi_bin_dirs() -> list[Path]:
    """Where the official installers put pixi: %LOCALAPPDATA%\\pixi\\bin on Windows,
    ~/.pixi/bin on POSIX (and for older Windows installs)."""
    dirs = []
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        dirs.append(Path(os.environ["LOCALAPPDATA"]) / "pixi" / "bin")
    dirs.append(Path.home() / ".pixi" / "bin")
    return dirs


def prepend_pixi_to_path() -> None:
    """A fresh pixi install is not on PATH until the shell restarts."""
    path = os.environ.get("PATH", "")
    pixi_path = os.path.expanduser("~/.pixi/bin")

    if os.path.isdir(pixi_path) and pixi_path not in path.split(os.pathsep):
        path = pixi_path + os.pathsep + path

    for bin_dir in reversed(pixi_bin_dirs()):
        text = str(bin_dir)
        if bin_dir.is_dir() and text not in path.split(os.pathsep):
            path = text + os.pathsep + path

    os.environ["PATH"] = path


def pixi_install_command() -> list[str]:
    if sys.platform == "win32":
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "ByPass",
                "-Command", f"$env:PIXI_VERSION='{PIXI_VERSION}'; irm -useb {PIXI_INSTALL_URL_WINDOWS} | iex"]
    if shutil.which("curl") is None:
        fail("pixi", f"curl is required to install pixi. Install curl, or install pixi "
                     f"manually: {REQUIREMENT_DOCS['pixi'][1]}")
    return ["sh", "-c", f"curl -fsSL {PIXI_INSTALL_URL_POSIX} | PIXI_VERSION={PIXI_VERSION} bash"]


def confirm_install(
    req_id: str,
    prompt: str,
    auto_env: str,
    default: bool = False,
) -> bool:
    """Ask before installing third-party software; skip the prompt in CI or when opted in."""
    if env_flag(auto_env) or env_flag("LUCY_YES") or env_flag("CI"):
        return True

    if not sys.stdin or not sys.stdin.isatty():
        fail(
            req_id,
            f"{prompt} needs confirmation in non-interactive mode. "
            f"Set LUCY_YES=1 (or only {auto_env}=1) or run from an interactive terminal.",
        )

    suffix = "[Y/n]" if default else "[y/N]"
    answer = input(f"{prompt} {suffix} ").strip().lower()

    if not answer:
        return default

    return answer in ("y", "yes")


def is_nix_environment() -> bool:
    """Return True if the current process appears to be running in a Nix environment."""
    return any(
        os.environ.get(name)
        for name in ("IN_NIX_SHELL", "NIX_PATH", "NIX_PROFILES")
    )


def is_nix_ld_enabled() -> bool:
    result = subprocess.run(
        ["nixos-option", "programs.nix-ld.enable"],
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        return False

    lines = result.stdout.splitlines()

    for i, line in enumerate(lines):
        if line.strip() == "Value:" and i + 1 < len(lines):
            return lines[i + 1].strip().lower() == "true"

    return False


def pixi_upgrade_hint(current: Optional[str], minimum: str) -> str:
    state = f"pixi {current} is older than {minimum}, the version Lucy needs" if current else "pixi is not installed"
    return f"{state}. Install pixi {PIXI_VERSION} with: {pixi_install_command()[-1]}"


def ensure_pixi(run_command: Callable = default_run_command, log: Log = print) -> None:
    """Make a new-enough pixi available, installing or upgrading it when allowed."""
    prepend_pixi_to_path()
    minimum = min_pixi_version()
    current = pixi_version()
    if current and version_at_least(current, minimum):
        return

    if env_flag("LUCY_SKIP_PIXI_UPGRADE"):
        fail("pixi", pixi_upgrade_hint(current, minimum))

    log(f"install: pixi {current} is older than {minimum} - installing {PIXI_VERSION} ..." if current
        else "install: pixi not found - installing via pixi.sh ...")
    log("install: (LUCY_SKIP_PIXI_UPGRADE=1 to abort; LUCY_PIXI_AUTO_UPGRADE=1 to skip prompt)")

    if confirm_install("pixi", "Install/upgrade pixi via https://pixi.sh?", "LUCY_PIXI_AUTO_UPGRADE", default=True):
        run_command(pixi_install_command())
    else:
        fail("pixi", pixi_upgrade_hint(current, minimum))
    prepend_pixi_to_path()

    current = pixi_version()
    if not current:
        fail("pixi", "pixi install finished but pixi is not on PATH. Add one of "
                     f"{', '.join(str(d) for d in pixi_bin_dirs())} to PATH and re-run.")
    if not version_at_least(current, minimum):
        fail("pixi", f"pixi {current} still below {minimum} after install.")


TMUX_INSTALL_COMMAND = ["pixi", "global", "install", "tmux"]


def tmux_manual_hint() -> str:
    if sys.platform == "darwin":
        return "pixi global install tmux   (or: brew install tmux)"
    return ("pixi global install tmux   "
            "(or: sudo apt install tmux / sudo dnf install tmux / sudo pacman -S tmux)")


def ensure_tmux(run_command: Callable = default_run_command, log: Log = print) -> Optional[str]:
    """Install tmux with `pixi global` when it is missing. Linux/macOS only.

    Any tmux already on PATH (system, Homebrew, an earlier pixi global install) is
    kept as is: a second copy in ~/.pixi/bin would shadow it, since launch_lucy.sh
    and Lucy.py put that directory first, and a tmux client cannot talk to a
    server started by another version. pixi global needs neither sudo nor a
    system package manager, and pixi is already there by now (ensure_pixi).

    tmux is only needed to launch, so a declined or failed install does not stop
    the build: the warning is returned, to be repeated at the end of the install.
    With nobody to ask, it stops like a missing pixi: Lucy would not start.
    """
    if sys.platform == "win32":
        return None
    prepend_pixi_to_path()
    if shutil.which("tmux"):
        return None

    def warn(reason: str) -> str:
        message = (f"{reason} './launch_lucy.sh' (Launch in Lucy.py) needs tmux on Linux/macOS. "
                   f"Install it with: {tmux_manual_hint()}")
        log(f"WARNING: {message}")
        return message

    if env_flag("LUCY_SKIP_TMUX_INSTALL"):
        return warn("tmux not found and LUCY_SKIP_TMUX_INSTALL is set.")

    log("install: tmux not found - installing it with 'pixi global install tmux' (no sudo) ...")
    log("install: (LUCY_SKIP_TMUX_INSTALL=1 to skip; LUCY_TMUX_AUTO_INSTALL=1 to skip prompt)")
    try:
        if not confirm_install("tmux", "Install tmux via pixi global?", "LUCY_TMUX_AUTO_INSTALL",
                               default=True):
            return warn("tmux install declined.")
        run_command(TMUX_INSTALL_COMMAND)
    except subprocess.CalledProcessError as exc:
        return warn(f"'pixi global install tmux' failed (exit code {exc.returncode}).")

    prepend_pixi_to_path()
    tmux_path = shutil.which("tmux")
    if not tmux_path:
        return warn("'pixi global install tmux' finished but tmux is not on PATH "
                    "(is PIXI_HOME set to somewhere other than ~/.pixi?).")
    log(f"install: tmux ready ({tmux_path}).")
    return None


def ensure_egl_driver(
    modules: list[str], run_command: Callable = default_run_command, log: Log = print
) -> Optional[str]:
    if not sys.platform.startswith("linux") or "gazebo" not in modules or has_egl_driver():
        return None

    def warn(reason: str) -> str:
        message = (f"{reason} Headless Gazebo cannot render without an EGL driver. "
                   f"Install it with: {MESA_EGL_HINT}")
        log(f"WARNING: {message}")
        return message

    command = mesa_egl_install_command()
    if command is None:
        return warn("No EGL driver found and no apt-get, dnf or pacman to install Mesa.")
    if os.geteuid() != 0:
        if shutil.which("sudo") is None:
            return warn("No EGL driver found and sudo is missing.")
        command = ["sudo", *command]
    log(f"install: no EGL driver found - installing Mesa with '{' '.join(command)}' ...")
    try:
        if not confirm_install("mesa", "Install Mesa EGL (needs sudo)?", "LUCY_MESA_AUTO_INSTALL",
                               default=True):
            return warn("Mesa EGL install declined.")
        run_command(command)
    except PrerequisiteError as exc:
        return warn(f"Mesa EGL not installed: {exc.issues[0]['detail']}")
    except subprocess.CalledProcessError as exc:
        return warn(f"'{' '.join(command)}' failed (exit code {exc.returncode}).")
    return None if has_egl_driver() else warn("Mesa was installed but no EGL driver is registered.")


MSVC_WINGET_ID = "Microsoft.VisualStudio.2022.BuildTools"
MSVC_WINGET_OVERRIDE = f"--quiet --wait --norestart --add {VC_TOOLS_COMPONENT}"


def msvc_install_command() -> list[str]:
    return [
        "winget", "install", "--id", MSVC_WINGET_ID,
        "--accept-source-agreements", "--accept-package-agreements",
        "--override", MSVC_WINGET_OVERRIDE,
    ]


def ensure_msvc(run_command: Callable = default_run_command, log: Log = print) -> None:
    """Install the MSVC build tools when missing. Windows only; no-op elsewhere.

    Only the compiler component is requested: the Windows SDK usually ships with
    Windows already, and the full C++ workload is several GB larger.
    """
    if sys.platform != "win32" or msvc_available():
        return
    if env_flag("LUCY_SKIP_MSVC_INSTALL"):
        fail("msvc", "MSVC build tools not found and LUCY_SKIP_MSVC_INSTALL is set.")
    if shutil.which("winget") is None:
        fail("msvc", "winget not found, so the build tools cannot be installed automatically.")

    log("install: MSVC build tools not found - installing via winget (roughly 1.5 GB) ...")
    log("install: (LUCY_SKIP_MSVC_INSTALL=1 to abort; LUCY_MSVC_AUTO_INSTALL=1 to skip prompt)")
    if confirm_install("msvc", "Install the Visual Studio Build Tools C++ compiler?", "LUCY_MSVC_AUTO_INSTALL"):
        run_command(msvc_install_command())
    else:
        fail("msvc", "MSVC install cancelled by user")

    if not msvc_available():
        fail("msvc", "winget finished but the C++ toolchain is still not detectable. "
                     "Open a new terminal, or install the workload from the Visual Studio Installer.")
    log("install: MSVC build tools ready.")


# --- build artifacts --------------------------------------------------------


def remove_build_artifacts(project_root: Path | str, log: Log = print) -> None:
    """Remove colcon build/install/log trees (also used by installer/clean.py)."""
    caches = sorted((Path(project_root) / ".pixi").glob("task-cache-*"))
    for target in [Path(project_root) / name for name in BUILD_ARTIFACT_DIRS] + caches:
        if target.exists():
            log(f"Removing {target}")
            safe_rmtree(target)


# --- pixi / build ------------------------------------------------------------


def pixi_command(args: list[str], env: str = "full") -> list[str]:
    """`pixi <args>` in the environment `env`."""
    if args[0] in ("install", "run"):
        args = [args[0], "-e", env, *args[1:]]
    return ["pixi", *args]


def pixi_run(project_root: Path | str, args: list[str], run_command: Callable, env: str = "full") -> int:
    return run_command(pixi_command(args, env), cwd=str(project_root))


def ensure_windows_libexec_shims(project_root: Path | str, log: Log = print) -> list[str]:
    """Give conda ROS packages the Windows launcher stubs they ship without.

    RoboStack installs its Python nodes as extensionless Unix scripts, which
    ros2 launch cannot exec because it resolves exec= through PATHEXT.
    Re-run after every pixi install, which recreates the environment.
    """
    if sys.platform != "win32":
        return []

    created = []
    for env_dir in sorted((Path(project_root) / ".pixi" / "envs").glob("*")):
        for script in sorted(env_dir.glob("Library/lib/*/*")):
            shim = script.with_suffix(".bat")
            if script.suffix or not script.is_file() or shim.exists():
                continue
            if script.with_suffix(".exe").exists() or script.with_suffix(".cmd").exists():
                continue
            try:
                if not script.open("rb").readline().startswith(b"#!"):
                    continue
            except OSError:
                continue
            shim.write_text(
                f'@echo off\r\n"%~dp0..\\..\\..\\python.exe" "%~dp0{script.name}" %*\r\n',
                encoding="ascii",
            )
            created.append(f"{script.parent.name}/{script.name}")

    if created:
        log(f"Windows: added {len(created)} launcher stubs for conda ROS nodes "
            f"(e.g. {', '.join(created[:3])})")
    return created


RPYUTILS_DLL_ORIGINAL = "@contextmanager\ndef add_dll_directories_from_env(env_name: str):\n"
RPYUTILS_DLL_UNLOCKED = "@contextmanager\ndef _add_dll_directories_from_env_unlocked(env_name: str):\n"
RPYUTILS_DLL_LOCKED = """

import threading

_dll_directories_lock = threading.RLock()


@contextmanager
def add_dll_directories_from_env(env_name: str):
    with _dll_directories_lock, _add_dll_directories_from_env_unlocked(env_name) as handles:
        yield handles
"""


def patch_windows_rpyutils_dll_lock(project_root: Path | str, log: Log = print) -> list[str]:
    """Stop concurrent ROS type imports failing with WinError 206 under Windows.

    Python nodes serving calls on threads import types concurrently; each first
    import adds every PATH directory to the DLL search list, and a few at once
    overflow it, so the import fails and every later call of that type retries it.
    """
    if sys.platform != "win32":
        return []

    patched = []
    for env_dir in sorted((Path(project_root) / ".pixi" / "envs").glob("*")):
        module = env_dir / "Lib" / "site-packages" / "rpyutils" / "add_dll_directories.py"
        if not module.is_file():
            continue
        source = module.read_text(encoding="utf-8")
        if RPYUTILS_DLL_UNLOCKED in source or RPYUTILS_DLL_ORIGINAL not in source:
            continue
        write_text_unlinked(
            module, source.replace(RPYUTILS_DLL_ORIGINAL, RPYUTILS_DLL_UNLOCKED) + RPYUTILS_DLL_LOCKED
        )
        patched.append(str(module))

    if patched:
        log("Windows: serialised rpyutils DLL directory changes "
            "(concurrent ROS type imports overflow the DLL search path without this)")
    return patched


def pixi_install(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print,
    env: str = "full",
) -> None:
    if not (Path(project_root) / "pixi.lock").is_file():
        log("No pixi.lock - running pixi lock (solves every platform in pixi.toml) ...")
        pixi_run(project_root, ["lock"], run_command)
    log(f"Pixi install (RoboStack Jazzy, environment {env}) ...")
    pixi_run(project_root, ["install"], run_command, env)
    ensure_windows_libexec_shims(project_root, log)
    patch_windows_rpyutils_dll_lock(project_root, log)


def build_local_realsense_optional(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print
) -> None:
    """Optional local librealsense build (Linux-targeted shell script)."""
    if not env_flag("LUCY_BUILD_REALSENSE"):
        log("RealSense: local build when needed: installer/build_local_realsense.sh")
        return
    if sys.platform == "win32":
        log("RealSense: LUCY_BUILD_REALSENSE set but the local build is Linux-only; skipping.")
        return
    log("LUCY_BUILD_REALSENSE enabled - building librealsense locally ...")
    script = Path(project_root) / "installer" / "build_local_realsense.sh"
    run_command(["bash", str(script)], cwd=str(project_root))


def ensure_macos_linker(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print,
    env: str = "full",
) -> None:
    if sys.platform != "darwin" or macos_linker.pixi_links_c(project_root, env):
        return
    sdk = macos_linker.active_sdk()
    log(f"The Pixi linker cannot read the macOS SDK {sdk}.")
    if macos_linker.command_line_tools_installed() and confirm_install(
        "macos-sdk",
        f"Use the Command Line Tools SDK instead (sudo xcode-select -s "
        f"{macos_linker.COMMAND_LINE_TOOLS_DIR})?",
        "LUCY_XCODE_SELECT_AUTO",
        default=True,
    ):
        run_command(["sudo", "xcode-select", "-s", macos_linker.COMMAND_LINE_TOOLS_DIR], check=False)
        if macos_linker.pixi_links_c(project_root, env):
            log("macOS linker OK with the Command Line Tools SDK.")
            return
    fail("macos-sdk", macos_linker.unreadable_sdk_help(sdk))


def prepare_colcon(project_root: Path | str, log: Log, selected: list[str], cat: dict) -> None:
    """Drop the builds of another Pixi environment or of unselected modules, tell colcon which modules to build.

    Sets COLCON_DEFAULTS_FILE and LUCY_COLCON_DEFAULTS_WRITTEN in os.environ, so it runs before
    anything that spawns a command in parallel."""
    env = module_selection.environment(selected, cat)
    if built_in_another_env(Path(project_root), env):
        log(f"The Pixi environment is now {env}: rebuilding everything from scratch.")
        remove_build_artifacts(project_root, log)
    note_build_env(Path(project_root), env)
    removed = module_selection.prune_unselected(project_root, selected, cat)
    if removed:
        log(f"Removed the builds of unselected modules: {', '.join(removed)}")
    defaults = module_selection.write_colcon_defaults(project_root, selected, cat)
    os.environ["COLCON_DEFAULTS_FILE"] = str(defaults)
    os.environ["LUCY_COLCON_DEFAULTS_WRITTEN"] = "1"  # the colcon-defaults task keeps this list


def build_tasks(project_root: Path | str, io: Callable, developer: bool = False,
                modules: Optional[list[str]] = None, needs: tuple[str, ...] = (),
                warm_up: bool = True) -> list[Task]:
    """The workspace build as tasks; `modules` None builds everything.

        macos_linker ─ colcon_prepare ─┬─ firmware_setup ─┬─ ros_build ────────┐
                                       │                  └─ lucyd_build ──────┤
                                       └─ panel_install ─ panel_build ─────────┴─ realsense_optional,
                                                                                  macos_warm_up

    Declared in the order the build always ran in, which is what `jobs=1` follows. Yarn runs in
    `panel_install` and again, as a dependency of `panel-build` in pixi.toml: kept so that
    --developer, which has no production build, still installs the panel dependencies."""
    cat = module_selection.catalog()
    selected = module_selection.module_ids(cat) if modules is None else modules
    env = module_selection.environment(selected, cat)
    root = project_root
    hardware = modules is None or "hardware" in modules

    def ros_build(run_command, log):
        log(f"Building ROS workspace (colcon), modules: {', '.join(selected)} ...")
        if drop_foreign_overlay(Path(root), env):
            log(f"Dropped the colcon setup scripts of another Pixi environment, building in {env}.")
        pixi_run(root, ["run", "ros-build"], run_command, env)

    def lucyd_build(run_command, log):
        log("Building lucyd (cargo) ...")
        pixi_run(root, ["run", "lucyd-build"], run_command, env)

    def panel_install(run_command, log):
        log("Installing control panel dependencies (yarn) ...")
        pixi_run(root, ["run", "panel-install"], run_command, env)

    def panel_build(run_command, log):
        log("Building the control panel for production ...")
        pixi_run(root, ["run", "panel-build"], run_command, env)

    return [
        # The prompt and sudo of a macOS linker fix need the bare terminal.
        io_task("macos_linker", lambda rc, log: ensure_macos_linker(root, rc, log, env), io,
                needs=needs, interactive=True, steps=0),
        io_task("colcon_prepare", lambda rc, log: prepare_colcon(root, log, selected, cat), io,
                needs=("macos_linker",), steps=0),
        # colcon builds lucy_api and the Rust firmwares, so cargo must exist first.
        io_task("firmware_setup",
                lambda rc, log: (setup_firmware_toolchain if hardware else setup_rust_toolchain)(root, rc, log, env),
                io, needs=("colcon_prepare",), steps=int(not (hardware and env_flag("LUCY_SKIP_FIRMWARE_SETUP")))),
        io_task("ros_build", ros_build, io, needs=("firmware_setup", "colcon_prepare")),
        io_task("lucyd_build", lucyd_build, io, needs=("firmware_setup",)),
        io_task("panel_install", panel_install, io, needs=("colcon_prepare",)),
        io_task("panel_build", panel_build, io, needs=("panel_install",), when=lambda: not developer),
        io_task("realsense_optional", lambda rc, log: build_local_realsense_optional(root, rc, log), io,
                needs=("ros_build", "lucyd_build", "panel_build"),
                steps=int(env_flag("LUCY_BUILD_REALSENSE") and sys.platform != "win32")),
        io_task("macos_warm_up", lambda rc, log: warm_up_macos_first_launch(root, rc, log, env), io,
                needs=("ros_build", "lucyd_build", "panel_build"), when=lambda: warm_up,
                steps=int(sys.platform == "darwin" and not env_flag("LUCY_SKIP_WARM_UP"))),
    ]


def build_workspace(
    project_root: Path | str,
    run_command: Callable = default_run_command,
    log: Log = print,
    developer: bool = False,
    modules: Optional[list[str]] = None,
) -> None:
    """Build the selected modules, one task after the other; `modules` None builds everything."""
    run_graph(build_tasks(project_root, shared_io(run_command, log), developer, modules))


def warm_up_macos_first_launch(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print,
    env: str = "full",
) -> None:
    if sys.platform != "darwin" or env_flag("LUCY_SKIP_WARM_UP"):
        return
    log("Warming up the first launch (macOS checks every new library once) ...")
    run_command(pixi_command(["run", "python", "installer/macos/warm_up.py"], env),
                check=False, cwd=str(project_root))


def setup_rust_toolchain(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print,
    env: str = "full",
) -> None:
    log("Rust toolchain (pixi run rust-setup) ...")
    pixi_run(project_root, ["run", "rust-setup"], run_command, env)


def setup_firmware_toolchain(
    project_root: Path | str, run_command: Callable = default_run_command, log: Log = print,
    env: str = "full",
) -> None:
    """Install the Rust/RP2040 toolchain into the Pixi env (idempotent).

    Runs ``pixi run firmware-setup`` before the colcon build, which compiles the host
    firmwares (host, mcu_bridge) and the rp2040 image, so an update never leaves a stale
    bridge talking an old protocol to freshly flashed boards. Without the toolchain colcon
    skips those packages with a warning. Skip with ``LUCY_SKIP_FIRMWARE_SETUP=1``.
    """
    if env_flag("LUCY_SKIP_FIRMWARE_SETUP"):
        log("Firmware toolchain: LUCY_SKIP_FIRMWARE_SETUP set — skipping")
        return
    log("Firmware toolchain (pixi run firmware-setup) ...")
    pixi_run(project_root, ["run", "firmware-setup"], run_command, env)


# --- lucy command -------------------------------------------------------------


def lucy_bin_dir() -> Path:
    """Where the `lucy` launcher goes: ~/.local/bin, like other per-user CLIs (LUCY_BIN_DIR overrides)."""
    return Path(os.environ.get("LUCY_BIN_DIR") or Path.home() / ".local" / "bin")


def install_lucy_command(project_root: Path | str, log: Log = print) -> Optional[str]:
    """Write the `lucy` launcher for this clone; returns a warning when its folder is not on PATH."""
    bin_dir = lucy_bin_dir()
    bin_dir.mkdir(parents=True, exist_ok=True)
    cli = Path(project_root).resolve() / "installer" / "lucy_cli.py"
    if sys.platform == "win32":
        shim = bin_dir / "lucy.cmd"
        shim.write_bytes(f'@"{sys.executable}" "{cli}" %*\r\n'.encode())
    else:
        shim = bin_dir / "lucy"
        shim.write_bytes((
            f'#!/bin/sh\n[ -x "{sys.executable}" ] || {{ echo "lucy: {sys.executable} not found. '
            f'Install Python 3, then run: python3 {cli.parents[1] / "install.py"}" >&2; exit 1; }}\n'
            f'exec "{sys.executable}" "{cli}" "$@"\n').encode())
        shim.chmod(0o755)
    log(f"lucy command: {shim} -> {cli}")
    on_path = any(Path(p).expanduser() == bin_dir for p in os.environ.get("PATH", "").split(os.pathsep) if p)
    if on_path:
        return None
    if sys.platform == "win32" and add_to_user_path(bin_dir):
        return f"{bin_dir} was added to your PATH: open a new terminal to use 'lucy'."
    rc = None if os.environ.get("LUCY_BIN_DIR") else add_to_shell_path(bin_dir)
    if rc:
        return f"{bin_dir} was added to your PATH in {rc}: open a new terminal to use 'lucy'."
    return (f"{bin_dir} is not on your PATH. Add it to use 'lucy', e.g. in ~/.bashrc or ~/.zshrc:\n"
            f'    export PATH="{bin_dir}:$PATH"')


def install_completions(project_root: Path | str, log: Log = print) -> Optional[str]:
    if sys.platform == "win32":
        return None
    scripts = Path(project_root).resolve() / "installer" / "completions"
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    zsh_dir = data / "zsh" / "site-functions"
    for script, target in ((scripts / "lucy.bash", data / "bash-completion" / "completions" / "lucy"),
                           (scripts / "_lucy", zsh_dir / "_lucy")):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(script, target)
        log(f"lucy completion: {target}")
    if Path(os.environ.get("SHELL", "")).name != "zsh" or not shutil.which("zsh"):
        return None
    try:
        lines = subprocess.run(["zsh", "-ic", "print -rl -- $fpath; (( $+functions[compdef] )) && print compdef"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, timeout=10).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        lines = []
    if str(zsh_dir) in lines and "compdef" in lines:
        return None
    rc = Path(os.environ.get("ZDOTDIR") or "~") / ".zshrc"
    compinit = "" if "compdef" in lines else "\n    autoload -Uz compinit && compinit"
    return (f"Tab completion for 'lucy' in zsh: add to {rc}, before compinit or oh-my-zsh if it has them:\n"
            f"    fpath=({zsh_dir} $fpath){compinit}")


def add_to_shell_path(directory: Path) -> Optional[Path]:
    """Add a folder to PATH in the zsh or Linux bash startup file; returns that file, None for other shells."""
    shell = Path(os.environ.get("SHELL", "")).name
    if shell == "zsh":
        rc = Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"
    elif shell == "bash" and sys.platform.startswith("linux"):
        rc = Path.home() / ".bashrc"
    else:
        return None
    line = f'export PATH="{directory}:$PATH"'
    try:
        if not rc.is_file() or line not in rc.read_text(encoding="utf-8", errors="replace"):
            with rc.open("a", encoding="utf-8") as f:
                f.write(f"\n# Lucy\n{line}\n")
    except OSError:
        return None
    return rc


def add_to_user_path(directory: Path) -> bool:
    """Append a folder to the user PATH (HKCU, no admin) and tell running programs. Windows only."""
    import ctypes
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as key:
            try:
                current, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                current, kind = "", winreg.REG_EXPAND_SZ
            if str(directory).lower() in (p.lower() for p in current.split(";")):
                return True
            winreg.SetValueEx(key, "Path", 0, kind, f"{current.rstrip(';')};{directory}".lstrip(";"))
    except OSError:
        return False
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x1A, 0x2
    ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
                                             SMTO_ABORTIFHUNG, 5000, None)
    return True


# --- flow --------------------------------------------------------------------


def require_disk_space(project_root: Path, log: Log = print) -> None:
    if env_flag("LUCY_SKIP_DISK_CHECK"):
        return
    log(f"Checking free disk space on {project_root} ...")
    shortfalls = disk_space_shortfalls(project_root)
    if shortfalls:
        fail("disk-space", disk_space_help(shortfalls))


def require_real_python() -> None:
    try:
        use_real_interpreter()
    except UnusablePythonError as exc:
        fail("host-python", str(exc))


def check_nix_ld() -> None:
    if is_nix_environment() and not is_nix_ld_enabled():
        raise NixLdError("Please enable `programs.nix-ld.enable = true;` in your NixOS configuration and rebuild your system before continuing. See README.md for details.")


def flow_tasks(root: Path, mode: InstallMode, developer: bool, skip_build: bool,
               modules: list[str], env: str, io: Callable) -> list[Task]:
    """Every task of an install, declared in the order they always ran in.

        disk_check, real_python, system_ros
          └ ensure_pixi ─ nix_ld ─ tmux, egl, msvc ─ prerequisites ─ [repair_clean ─ repair_lock] ─ [local_environment] ─ pixi_install
              └ (build_tasks: linker, colcon_prepare, then firmware + ROS and the panel together)
                  └ lucy_command

    tmux, egl, msvc and everything that prompts are `interactive`: they run alone."""
    skip_build = bool(skip_build)
    repair = mode == "repair"
    rebuild = mode == "build-only"

    def system_ros(run_command, log):
        notice = system_ros_notice(drop_system_ros())
        if notice:
            log(f"NOTE: {notice}")

    def local_lock(run_command, log):
        if local_environment.ensure(root, module_selection.local_features(modules, module_selection.catalog())):
            log("Pixi lock (environment local: the selected modules' features) ...")
            pixi_run(root, ["lock"], run_command)

    def lucy_command(run_command, log):
        avr = avr_toolchain_warning(root) if "arduino_mega" in modules else None
        return [w for w in [avr, install_lucy_command(root, log), install_completions(root, log)] if w]

    tasks = [
        io_task("disk_check", lambda rc, log: require_disk_space(root, log), io, when=lambda: not rebuild),
        Task("real_python", require_real_python, steps=0),
        io_task("system_ros", system_ros, io, steps=0),
        io_task("ensure_pixi", lambda rc, log: ensure_pixi(rc, log), io,
                needs=("disk_check", "real_python", "system_ros"), interactive=True, steps=0),
        # After ensure_pixi: pixi global binaries need nix-ld on NixOS.
        Task("nix_ld", check_nix_ld, needs=("ensure_pixi",), steps=0),
        io_task("tmux", lambda rc, log: ensure_tmux(rc, log), io,
                needs=("nix_ld",), interactive=True, steps=0),
        io_task("egl", lambda rc, log: ensure_egl_driver(modules, rc, log), io,
                needs=("nix_ld",), interactive=True, steps=0),
        io_task("msvc", lambda rc, log: ensure_msvc(rc, log), io,
                needs=("nix_ld",), when=lambda: not skip_build, interactive=True, steps=0),
        io_task("prerequisites",
                lambda rc, log: require_prerequisites(developer=developer, project_root=root,
                                                      require_build_tools=not skip_build),
                io, needs=("tmux", "egl", "msvc"), interactive=True, steps=0),
        io_task("repair_clean",
                lambda rc, log: (log("Repair: removing colcon artifacts (build/, install/, log/) ..."),
                                 remove_build_artifacts(root, log)),
                io, needs=("prerequisites",), when=lambda: repair),
        io_task("repair_lock",
                lambda rc, log: (log("Repair: re-solving Pixi lock (pixi lock) ..."),
                                 pixi_run(root, ["lock"], rc)),
                io, needs=("repair_clean",), when=lambda: repair),
        io_task("local_environment", local_lock, io,
                needs=("repair_lock",), when=lambda: not rebuild and env == module_selection.LOCAL, steps=0),
        io_task("pixi_install", lambda rc, log: pixi_install(root, rc, log, env), io,
                needs=("local_environment",), when=lambda: not rebuild),
    ]
    if skip_build:
        tasks.append(io_task("skip_build", lambda rc, log: log("Skipping workspace build (--skip-build)."),
                             io, needs=("pixi_install",), steps=0))
    else:
        tasks += build_tasks(root, io, developer, modules, needs=("pixi_install",), warm_up=not rebuild)
        tasks.append(io_task("lucy_command", lucy_command, io,
                             needs=("realsense_optional", "macos_warm_up"), steps=0))
    return tasks


def run_flow(
    project_root: Path | str,
    mode: InstallMode = "install",
    *,
    developer: Optional[bool] = None,
    skip_build: bool = False,
    modules: Optional[list[str]] = None,
    run_command: Callable = default_run_command,
    log: Log = print,
    io: Optional[Callable] = None,
    jobs: int = 1,
    cancel: Optional[Callable[[], None]] = None,
) -> dict:
    """Run a full install/update/repair/build-only; returns a summary.

    `modules`, the picked modules, replaces the saved selection; None keeps it.

    The steps are a task graph (flow_tasks). By default they run one after the other with
    `run_command` and `log`. `io` gives each task a lane of its own (Lanes.lane), `jobs` > 1
    lets independent tasks run together, and `cancel` kills what they run when one of them fails."""
    root = Path(project_root)
    for moved in move_legacy_config(root):
        log(f"Moved {moved.name} to {moved.parent.relative_to(root)}/ (launcher/ replaced workspace/)")
    cat = module_selection.catalog()
    path = module_selection.save(root, module_selection.picked(root, cat) if modules is None else modules, cat)
    modules = module_selection.selected(root, cat)
    log(f"Modules: {', '.join(modules)} (saved to {path})")
    env = module_selection.environment(modules, cat)
    load_dotenv(root)
    if developer is None:
        developer = env_flag("DEV")

    tasks = flow_tasks(root, mode, developer, skip_build, modules, env, io or shared_io(run_command, log))
    results = run_graph(tasks, jobs if io else 1, cancel)

    warnings = [w for w in [results.get("tmux"), results.get("egl")] if w]
    warnings.extend(results.get("lucy_command") or [])
    return {"mode": mode, "developer": developer, "modules": modules, "environment": env,
            "skip_build": skip_build, "warnings": warnings}


def estimate_steps(mode: InstallMode, skip_build: bool, developer: bool, modules: list[str]) -> int:
    """How many steps run_flow will open (a `log("... ...")` each), for the display's total.

    Counted on the task graph: what each active task says it opens. A guess: the display raises
    it when more steps show up."""
    tasks = flow_tasks(ROOT, mode, developer, skip_build, modules, "full", shared_io(print, print))
    return sum(task.steps for task in tasks if task.when())


DEFAULT_JOBS = 2  # the panel next to the ROS build: the graph has no wider stage


def parallel_jobs(env: Optional[dict] = None) -> int:
    """Tasks allowed to run together with the live display; LUCY_JOBS=1 forces one at a time.

    Without the display (--plain, CI, no terminal) install.py never runs tasks together: their
    output would interleave with nothing to tell the lines apart."""
    raw = str((os.environ if env is None else env).get("LUCY_JOBS", "")).strip()
    return int(raw) if raw.isdigit() and int(raw) >= 1 else DEFAULT_JOBS


def start_command() -> str:
    """`lucy`, or its full path while this terminal does not find it."""
    if shutil.which("lucy"):
        return "lucy"
    return str(lucy_bin_dir() / ("lucy.cmd" if sys.platform == "win32" else "lucy"))


def install_complete(modules: list[str], start: str, fancy: bool) -> str:
    def paint(code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if fancy else text

    rows = [
        ("Modules", ", ".join(modules)),
        ("Commands", "lucy list, lucy add <module>, lucy remove <module>, lucy update, lucy build, lucy doctor"),
        ("Start Lucy", paint("1;36", start)),
    ]
    width = max(len(name) for name, _ in rows)
    title = paint("1;32", "✔ Lucy is installed") if fancy else "Install complete."
    return "\n".join([f"\n{title}\n", *(f"  {paint('2', name.ljust(width))}  {value}" for name, value in rows)])


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Lucy setup (pixi install, colcon build, panel build).",
    )
    parser.add_argument("mode", nargs="?", default=None,
                        choices=["install", "update", "repair", "build-only"],
                        help="Install operation (default: install)")
    parser.add_argument("--update", action="store_true", help="Same as the default install")
    parser.add_argument("--repair", action="store_true",
                        help="Wipe build/install/log, re-lock")
    parser.add_argument("--build-only", action="store_true", help="Same as the default install")
    parser.add_argument("--skip-build", action="store_true", help="Pixi install only (CI)")
    parser.add_argument("--plain", action="store_true",
                        help="Print every line of output instead of the live progress display "
                             "(always the case without a terminal)")
    parser.add_argument("--developer", action="store_true",
                        help="Developer install (requires git; dev panel instead of a production build)")
    parser.add_argument("--profile", choices=list(module_selection.catalog()["profiles"]),
                        help="Start from this set of modules (a new clone gets default)")
    parser.add_argument("--modules", metavar="A,B,C",
                        help="Install only these modules (core and dependencies are added) and save "
                             "the choice; default: the saved choice, else every module")
    args = parser.parse_args(argv)
    cat = module_selection.catalog()
    fresh = module_selection.load(ROOT) is None and not (ROOT / "install").is_dir()
    profile = args.profile or ("default" if fresh and args.modules is None else None)
    if profile is not None or args.modules is not None:
        try:
            base = module_selection.profile(profile, cat) if profile else []
            extra = module_selection.parse_list(args.modules) if args.modules else []
            module_selection.resolve([*base, *extra], cat)
            args.modules = list(dict.fromkeys([*base, *extra]))
        except ValueError as exc:
            parser.error(str(exc))

    for flag, mode in (("repair", "repair"), ("build_only", "build-only"), ("update", "update")):
        if getattr(args, flag) and not args.mode:
            args.mode = mode
            break
    args.mode = args.mode or "install"
    return args


def main(argv: Optional[list[str]] = None) -> int:
    global confirm_install, print_prerequisite_report
    args = parse_args(argv)
    flow = {}
    display = None
    lanes = None
    close_display = lambda: display.close() if display else None  # noqa: E731
    if not args.plain and Progress.usable():
        load_dotenv(ROOT)
        cat = module_selection.catalog()
        modules = args.modules if args.modules is not None else module_selection.selected(ROOT, cat)
        developer = True if args.developer else env_flag("DEV")
        display = Progress(estimate_steps(args.mode, args.skip_build, developer, modules),
                           log_path=Path.home() / ".cache" / "lucy" / "install.log")
        lanes = Lanes(display)
        flow = {"run_command": lanes.run_command, "log": lanes.log, "io": lanes.lane,
                "jobs": parallel_jobs(), "cancel": lanes.cancel}
        # Prompts and direct prints need the bare terminal.
        confirm_install = display.suspending(confirm_install)
        print_prerequisite_report = display.suspending(print_prerequisite_report)
    try:
        summary = run_flow(
            ROOT, args.mode,
            developer=True if args.developer else None,
            skip_build=args.skip_build,
            modules=args.modules,
            **flow,
        )
    except PrerequisiteError as exc:
        close_display()
        print(str(exc), file=sys.stderr)
        return 1
    except (subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        close_display()
        print(f"Install failed: {exc}", file=sys.stderr)
        return 1
    except NixLdError as exc:
        close_display()
        print(f"MANUAL ACTION NEEDED: {exc}", file=sys.stderr)
        return 1
    except BaseException:
        if lanes:
            lanes.cancel()  # Ctrl-C or a bug: nothing keeps running behind the prompt
        close_display()  # cursor back, then the traceback
        raise
    close_display()

    # Repeated here: the first mention scrolled away behind the build.
    for warning in summary.get("warnings", []):
        print(f"WARNING: {warning}\n", file=sys.stderr, flush=True)
    if args.skip_build:
        print("Pixi environment ready. Run 'pixi run build' or re-run without --skip-build.")
    else:
        print(install_complete(summary["modules"], start_command(), not args.plain and Progress.usable(sys.stdout)))
    return 0


if __name__ == "__main__":
    # Piped to a file or an AI agent, stdout would otherwise come after the errors it explains.
    if sys.stdout:
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())

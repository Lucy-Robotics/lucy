#!/usr/bin/env python3
from __future__ import annotations

import logging
import os
import platform
import shutil
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

log = logging.getLogger("rust")


def is_windows() -> bool:
    return platform.system() == "Windows"


def is_android() -> bool:
    return bool(os.environ.get("ANDROID_ROOT"))


def require_pixi_env() -> Path:
    prefix = os.environ.get("CONDA_PREFIX", "").strip()
    if not prefix:
        log.error("CONDA_PREFIX is unset.")
        log.info("   Run via Pixi so the toolchain stays inside the workspace env:")
        log.info("     pixi run rust-setup")
        sys.exit(1)
    return Path(prefix)


def configure_cargo_homes(conda_prefix: Path) -> Path:
    cargo_home = conda_prefix / "cargo"
    rustup_home = conda_prefix / "rustup"
    cargo_home.mkdir(parents=True, exist_ok=True)
    rustup_home.mkdir(parents=True, exist_ok=True)

    os.environ["CARGO_HOME"] = str(cargo_home)
    os.environ["RUSTUP_HOME"] = str(rustup_home)

    cargo_bin = cargo_home / "bin"
    cargo_bin.mkdir(parents=True, exist_ok=True)
    sep = ";" if is_windows() else ":"
    path = os.environ.get("PATH", "")
    prefix = str(cargo_bin)
    if not path.startswith(prefix + sep) and path != prefix:
        os.environ["PATH"] = f"{prefix}{sep}{path}" if path else prefix
    return cargo_bin


def rustup_init_url() -> str:
    system = platform.system()
    machine = platform.machine().lower()

    if system == "Windows":
        return "https://win.rustup.rs/x86_64"

    if system == "Darwin":
        triple = "aarch64-apple-darwin" if machine in ("arm64", "aarch64") else "x86_64-apple-darwin"
    elif system == "Linux":
        if machine in ("aarch64", "arm64"):
            triple = "aarch64-unknown-linux-gnu"
        elif machine in ("x86_64", "amd64"):
            triple = "x86_64-unknown-linux-gnu"
        else:
            raise RuntimeError(f"unsupported Linux arch for rustup-init: {machine}")
    else:
        raise RuntimeError(f"unsupported OS for rustup-init: {system}")

    return f"https://static.rust-lang.org/rustup/dist/{triple}/rustup-init"


def download(url: str, dest: Path) -> None:
    log.info(f"Downloading {url} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "lucy-rust-setup"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
        shutil.copyfileobj(resp, out)


def install_rustup(cargo_bin: Path) -> None:
    rustup = cargo_bin / ("rustup.exe" if is_windows() else "rustup")
    if rustup.exists():
        result = subprocess.run([str(rustup), "--version"], capture_output=True, text=True)
        log.info(f"rustup already installed (Pixi env): {result.stdout.strip()}")
        return

    log.warning("rustup not found in Pixi env - installing automatically...")
    url = rustup_init_url()
    if is_windows():
        init_path = Path.home() / "rustup-init.exe"
    else:
        init_path = Path(os.environ["CARGO_HOME"]) / "rustup-init"

    try:
        download(url, init_path)
        if not is_windows():
            init_path.chmod(init_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        log.info("Running rustup installer (this may take a few minutes)...")
        subprocess.run(
            [
                str(init_path),
                "-y",
                "--default-toolchain",
                "stable",
                "--profile",
                "minimal",
                "--no-modify-path",
            ],
            check=True,
        )
        log.info("rustup installed into Pixi env")
    except Exception as e:
        log.error(f"Failed to install rustup: {e}")
        log.info("   Check network access to static.rust-lang.org")
        sys.exit(1)
    finally:
        if init_path.exists():
            init_path.unlink()

    if not rustup.exists():
        log.error("rustup binary missing after install")
        sys.exit(1)


def use_minimal_toolchain() -> None:
    # A rustup found on the user's PATH installs the default profile and its 900 MB of docs.
    for args in (
        ["set", "profile", "minimal"],
        ["default", "stable"],
        ["component", "remove", "rust-docs"],
    ):
        subprocess.run(["rustup", *args], check=False, capture_output=True)


def setup_host_toolchain() -> None:
    install_rustup(configure_cargo_homes(require_pixi_env()))
    use_minimal_toolchain()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    setup_host_toolchain()
    cargo = shutil.which("cargo")
    result = subprocess.run([cargo, "--version"], capture_output=True, text=True) if cargo else None
    if result is None or result.returncode != 0:
        log.error(f"cargo does not run: {result.stderr.strip() if result else 'not on PATH'}")
        return 1
    log.info(result.stdout.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())

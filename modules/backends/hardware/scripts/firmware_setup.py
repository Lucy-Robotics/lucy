#!/usr/bin/env python3
"""
Cross-platform firmware toolchain setup for Lucy.

Designed to be zero-touch under Pixi:

    pixi run firmware-setup

Installs rustup, and for the rp2040 firmware module thumbv6m-none-eabi + elf2uf2-rs, into the **active Pixi env**
(``$CONDA_PREFIX/cargo`` + ``$CONDA_PREFIX/rustup``). No sudo for the toolchain.
``. "$HOME/.cargo/env"`` is not required. elf2uf2 is built without serial.

On Linux, also installs USB-serial udev rules (Pico + Feetech) when sudo is
available, and applies a temporary chmod on already-plugged matching TTYs so
host firmwares can open the port without dialout. Skip with
``LUCY_SKIP_USB_ACCESS=1``. Firmwares are colcon packages: ``pixi run build`` compiles them.

Do not run the whole script as root; sudo is only used for udev/chmod.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file()) / "installer"))
import module_selection  # noqa: E402
from firmware_cargo_env import configure_cargo_homes
from firmware_cargo_env import is_android
from firmware_cargo_env import is_windows
from firmware_cargo_env import require_pixi_env
from rust_toolchain import install_rustup
from rust_toolchain import use_minimal_toolchain
from firmware_log import enable_ansi
from firmware_log import get_logger

log = get_logger()


def refuse_if_root() -> None:
    if is_windows():
        return
    # proot-distro on Android logs in as a fake root that cannot reach the system.
    if hasattr(os, "geteuid") and os.geteuid() == 0 and not is_android():
        log.error("Do not run firmware-setup as root / with sudo.")
        log.info("   Re-run as your user:  pixi run firmware-setup")
        sys.exit(1)


def install_elf2uf2() -> None:
    """ELF→UF2 only — skip default serial feature (needs libudev on Linux)."""
    result = subprocess.run(
        ["cargo", "install", "--list"],
        capture_output=True,
        text=True,
        check=True,
    )
    if "elf2uf2-rs" in result.stdout:
        log.ok("elf2uf2-rs already installed")
        return

    log.info("   Installing elf2uf2-rs --no-default-features ...")
    subprocess.run(
        ["cargo", "install", "elf2uf2-rs", "--no-default-features"],
        check=True,
    )
    log.ok("elf2uf2-rs installed")


def load_usb_module():
    """firmware_usb_access, or None: a USB failure must not fail toolchain setup."""
    try:
        import importlib.util

        usb_path = Path(__file__).resolve().parent / "firmware_usb_access.py"
        spec = importlib.util.spec_from_file_location("firmware_usb_access", usb_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {usb_path}")
        usb_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(usb_mod)
        # Ask for sudo now rather than minutes later at the USB step.
        usb_mod.prime_sudo()
        return usb_mod
    except Exception as exc:  # pragma: no cover - never fail toolchain setup on USB ACL
        log.warning(f"USB access step failed (toolchain still OK): {exc}")
        return None


def main() -> None:
    enable_ansi()
    log.info("=" * 60)
    log.info("Lucy Firmware Toolchain Setup")
    log.info("=" * 60)

    refuse_if_root()
    usb_mod = load_usb_module()
    conda_prefix = require_pixi_env()
    cargo_bin = configure_cargo_homes(conda_prefix)
    log.info(f"Pixi env: {conda_prefix}")
    log.info(f"CARGO_HOME={os.environ['CARGO_HOME']}")
    log.info(f"RUSTUP_HOME={os.environ['RUSTUP_HOME']}")

    log.step(1, 4, "Checking for rustup...")
    install_rustup(cargo_bin)

    use_minimal_toolchain()

    rp2040 = "rp2040" in module_selection.selected()
    log.step(2, 4, "Installing thumbv6m-none-eabi target...")
    if not rp2040:
        log.info("   rp2040 firmware not installed: skipped")
    else:
        try:
            subprocess.run(
                ["rustup", "target", "add", "thumbv6m-none-eabi"],
                check=True,
                capture_output=True,
                text=True,
            )
            log.ok("ARM Cortex-M0+ target installed")
        except subprocess.CalledProcessError as e:
            log.error(f"Failed to install target: {e.stderr}")
            sys.exit(1)

    log.step(3, 4, "Installing elf2uf2-rs...")
    if not rp2040:
        log.info("   rp2040 firmware not installed: skipped")
    else:
        try:
            install_elf2uf2()
        except subprocess.CalledProcessError as e:
            log.error(f"Failed to install elf2uf2-rs: {e}")
            sys.exit(1)

    log.step(4, 4, "Verifying installation...")
    checks: list[tuple[str, list[str] | None]] = [
        ("rustc", ["rustc", "--version"]),
        ("cargo", ["cargo", "--version"]),
    ]
    if rp2040:
        # elf2uf2-rs 2.x has no --version flag; presence + --help is enough.
        checks.append(("elf2uf2-rs", None))
    all_ok = True
    for name, cmd in checks:
        binary = cargo_bin / (f"{name}.exe" if is_windows() else name)
        if cmd is None:
            if binary.is_file() and os.access(binary, os.X_OK):
                log.ok(f"{name}: {binary}")
            else:
                log.error(f"{name}: NOT FOUND under {cargo_bin}")
                all_ok = False
            continue
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            version = result.stdout.strip().split("\n")[0]
            log.ok(f"{name}: {version}")
        except (subprocess.CalledProcessError, FileNotFoundError):
            log.error(f"{name}: NOT FOUND under {cargo_bin}")
            all_ok = False

    # Permanent udev when sudo works; temporary chmod for already-plugged boards.
    # Skip with LUCY_SKIP_USB_ACCESS=1. A USB failure must not fail toolchain setup.
    if usb_mod is not None:
        try:
            usb_mod.ensure_usb_access()
        except Exception as exc:  # pragma: no cover - never fail toolchain setup on USB ACL
            log.warning(f"USB access step failed (toolchain still OK): {exc}")

    log.info("\n" + "=" * 60)
    if all_ok:
        log.ok("Firmware toolchain setup complete!")
        log.info("   Tools live inside the Pixi env. No shell config needed.")
        log.info("\nNext:")
        log.info("  pixi run build                      # whole workspace, firmwares included")
        log.info("  pixi run firmware-build-host       # host firmware (Feetech over USB-serial)")
        log.info("  pixi run firmware-build-mcu-bridge  # host mcu_bridge only")
        log.info("  pixi run firmware-build-rp2040      # RP2040 UF2 + host mcu_bridge")
        log.info("  pixi run firmware-flash")
    else:
        log.error("Setup incomplete")
        sys.exit(1)
    log.info("=" * 60)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Point rustup/cargo at the active Pixi env, then exec a command.

Multi-platform replacement for former firmware_cargo_env.sh / .bat activation
hooks. Pixi firmware tasks invoke this so cargo/rustc/elf2uf2-rs resolve under
``$CONDA_PREFIX/{cargo,rustup}`` without platform-specific shell scripts.

Usage::

    python scripts/firmware_cargo_env.py cargo build --release ...
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from firmware_log import enable_ansi
from firmware_log import get_logger

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file()) / "installer"))
import rust_toolchain  # noqa: E402
from rust_toolchain import configure_cargo_homes  # noqa: E402
from rust_toolchain import is_android  # noqa: E402,F401
from rust_toolchain import is_windows  # noqa: E402,F401
from rust_toolchain import require_pixi_env  # noqa: E402

log = get_logger()
rust_toolchain.log = log


def main(argv: list[str] | None = None) -> int:
    enable_ansi()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(
            "Usage: python scripts/firmware_cargo_env.py <command> [args...]",
            file=sys.stderr,
        )
        return 2

    configure_cargo_homes(require_pixi_env())
    try:
        completed = subprocess.run(args, check=False)
    except FileNotFoundError:
        log.error(f"command not found: {args[0]}")
        log.info("   Run: pixi run firmware-setup")
        return 127
    return int(completed.returncode)


if __name__ == "__main__":
    sys.exit(main())

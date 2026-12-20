#!/usr/bin/env python3
"""
CI-friendly colcon test.

Features:
- Stable package skips.
- Disables pytest plugin autoloading.
- Forwards additional arguments to colcon test.
- Dumps colcon test results on failure.
- Dumps relevant failed test logs on failure.
- Works natively on Windows, Linux, and macOS.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = next(p for p in Path(__file__).resolve().parents if (p / "pixi.toml").is_file())  # repo root

BASE_SKIP = [
    "lucy_cli",
    "lucy_config_pipeline",
    "lucy_control_supervisor",
    "camera_ros",
]

FAILURE_PATTERN = re.compile(
    r"FAILED|ERROR|Failed|Traceback|NO TESTS RAN"
)

CTEST_FAILURE_PATTERN = re.compile(
    r"Failed|FAILED"
)


def run(command: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    """Run a command while preserving its output."""
    return subprocess.run(
        command,
        cwd=ROOT,
        check=check,
        text=True,
    )


def get_skipped_packages() -> list[str]:
    """Return packages that should be excluded from testing."""
    return list(BASE_SKIP)


def package_selection(environ) -> list[str]:
    """Select the packages named in CI_COLCON_ONLY, else every package but the skipped ones."""
    only = environ.get("CI_COLCON_ONLY", "").split()
    if only:
        return ["--packages-select", *only]
    return ["--packages-skip", *get_skipped_packages()]


def guard_environment(environ) -> None:
    """Make pytest fail the run on a skip that is not a platform skip."""
    scripts = str(ROOT / ".github" / "scripts")
    environ["PYTHONPATH"] = os.pathsep.join(filter(None, [scripts, environ.get("PYTHONPATH")]))
    plugins = ["-p ci_skip_guard"]
    if environ.get("CI_COLCON_ONLY"):
        plugins.append("-p pytest_cov")
    environ["PYTEST_ADDOPTS"] = " ".join(filter(None, [*plugins, environ.get("PYTEST_ADDOPTS")]))


def tail_file(path: Path, lines: int) -> None:
    """Print the last N lines of a text file."""
    try:
        content = path.read_text(
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return

    tail = content.splitlines()[-lines:]

    for line in tail:
        print(line)


def contains_pattern(path: Path, pattern: re.Pattern[str]) -> bool:
    """Return True if a file contains the supplied regex."""
    try:
        content = path.read_text(
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return False

    return bool(pattern.search(content))


def dump_failure_logs() -> None:
    """Dump colcon test results and relevant failure logs."""

    print("::group::colcon test-result")

    command = ["colcon", "test-result", "--verbose"]

    subprocess.run(
        command,
        cwd=ROOT,
        check=False,
    )

    print("::endgroup::")

    print("::group::Failed test logs")

    log_dir = ROOT / "log"

    if log_dir.is_dir():
        for path in log_dir.rglob("*"):
            if not path.is_file():
                continue

            if path.name not in {"stdout.log", "stderr.log"}:
                continue

            # Match the original:
            # */test_*/*
            try:
                relative = path.relative_to(log_dir)
            except ValueError:
                continue

            if not any(part.startswith("test_") for part in relative.parts):
                continue

            if contains_pattern(path, FAILURE_PATTERN):
                print(f"--- {path} ---")
                tail_file(path, 120)

    # Match:
    # build/*/Testing/Temporary/LastTest.log
    build_dir = ROOT / "build"

    if build_dir.is_dir():
        for path in build_dir.glob("*/Testing/Temporary/LastTest.log"):
            if contains_pattern(path, CTEST_FAILURE_PATTERN):
                print(f"--- {path} ---")
                tail_file(path, 80)

    print("::endgroup::")


def main() -> int:
    os.chdir(ROOT)

    # Disable pytest's automatic third-party plugin discovery.
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    guard_environment(os.environ)

    args = [
        "colcon",
        "test",
        "--return-code-on-test-failure",
        *package_selection(os.environ),
        *sys.argv[1:],
    ]

    result = run(args)

    if result.returncode != 0:
        dump_failure_logs()

    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

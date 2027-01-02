# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import time

from lucy_config_generator.data_dir import CACHE_DIR_ENV
from lucy_config_generator.data_dir import CONFIG_DIR_ENV
from lucy_config_generator.data_dir import SIM_MESHES_DIR_ENV
from lucy_config_generator.sim_meshes import sim_meshes_root

from .models import PipelinePaths
from .process_tree import kill_tree
from .process_tree import own_group
from .request import PipelineAbort
from .request import PipelineCancelled
from .request import PipelineRequest
from ..error_format import format_error_lines

FIRMWARE_BACKEND = "hardware"
TIMEOUT_SECONDS = 180.0
POLL_SECONDS = 0.1


def is_installed(backend: str) -> bool:
    return importlib.util.find_spec(f"lucy_{backend}") is not None


def backends_to_run(
    request: PipelineRequest, active_backend: str | None, *, builds_firmware: bool
) -> list[str]:
    backends = [active_backend] if active_backend else []
    if not request.simulation_only and (
        builds_firmware or is_installed(FIRMWARE_BACKEND)
    ):
        backends.append(FIRMWARE_BACKEND)
    return list(dict.fromkeys(backends))


def run_backend_stack(
    backend: str,
    paths: PipelinePaths,
    *,
    config_yaml: str,
    work_dir: Path,
    updates_cache: bool,
    cancelled: Callable[[], bool] = lambda: False,
    timeout_seconds: float = TIMEOUT_SECONDS,
) -> None:
    package = f"lucy_{backend}"
    if not is_installed(backend):
        raise _refusal(backend, [f"{package} is not installed"])
    work_dir.mkdir(parents=True)
    config = work_dir / "config.yaml"
    config.write_text(config_yaml, encoding="utf-8")
    env = {**os.environ, CONFIG_DIR_ENV: str(paths.config_dir)}
    if not updates_cache:
        env[SIM_MESHES_DIR_ENV] = str(sim_meshes_root())
        env[CACHE_DIR_ENV] = str(work_dir / "cache")
    command = [
        *(sys.executable, "-m", f"{package}.stack"),
        *(str(paths.robot_root), str(work_dir / "run"), "--config", str(config)),
    ]
    log = work_dir / "stderr.log"
    with log.open("wb") as stderr:
        process = subprocess.Popen(
            command,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=stderr,
            **own_group(),
        )
        try:
            code = _wait(process, backend, cancelled, timeout_seconds)
        finally:
            kill_tree(process)
    if code != 0:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        lines = [line.strip() for line in lines if line.strip()]
        raise _refusal(backend, lines or [f"{package}.stack exited with code {code}"])


def _wait(
    process: subprocess.Popen,
    backend: str,
    cancelled: Callable[[], bool],
    timeout_seconds: float,
) -> int:
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            return process.wait(timeout=POLL_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        if cancelled():
            raise PipelineCancelled("during generate", [])
        if time.monotonic() >= deadline:
            raise _refusal(backend, [f"no answer after {timeout_seconds:g}s"])


def _refusal(backend: str, lines: list[str]) -> PipelineAbort:
    first = next((i for i, x in enumerate(lines) if x.startswith("error: ")), None)
    if first is not None:
        lines = [lines[first].removeprefix("error: "), *lines[first + 1 :]]
    reason = lines[0] if first is not None else lines[-1]
    return PipelineAbort(
        f"the {backend} backend cannot generate its files: {reason}",
        format_error_lines(lines),
    )

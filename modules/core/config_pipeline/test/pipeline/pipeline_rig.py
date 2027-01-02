# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import os
from pathlib import Path
import subprocess
from typing import Any

from lucy_config_generator.file_lock import LockBusy
from lucy_config_pipeline.core.pipeline import backend_stack
from lucy_config_pipeline.core.pipeline import build
from lucy_config_pipeline.core.pipeline import execute
from lucy_config_pipeline.core.pipeline import flash
from lucy_config_pipeline.core.pipeline import render_phase
from lucy_config_pipeline.core.pipeline.models import PipelinePaths
from lucy_config_pipeline.core.pipeline.request import PipelineRequest
from lucy_config_pipeline.core.validation import ValidationReport
from lucy_config_store.seeding import prepare_config_dir
from lucy_config_store.store import ConfigStore
import pytest


class Rig:
    def __init__(self, root: Path, config: str = "hardware", source: str = "fw"):
        self.source = source
        self.active_backend: str | None = "hardware"
        self.during: dict[str, Callable[[], object]] = {}
        self.seen: list[object] = []
        self.serials = {"a": "SERA", "b": "SERB"}
        self.events: list[str] = []
        self.failing: set[str] = set()
        self.cancel_on = ""
        self.reload_answer = (True, "ok")
        self.usb_ready: Callable[[str], bool] = lambda _serial: True
        self.uptime: Callable[[str, float], bool] = lambda _topic, _timeout: True
        self.feedback: list[dict] = []
        self.feedback_failing_on = ""
        self.build_dir = root / "src" / source / "build"
        self.build_dir.mkdir(parents=True, exist_ok=True)
        (self.build_dir / "CMakeCache.txt").touch()
        self.paths = PipelinePaths(
            config_dir=root / config,
            urdf_xacro=root / "robot.urdf.xacro",
            base_path=root,
            robot_root=root,
            workspace_src=root / "src",
        )
        self.paths.urdf_xacro.touch()
        store = self.store()
        if store.active_yaml.is_file():
            return
        store.write_named_yaml("mine", "version: 1\n")
        store.activate("mine")
        store._update_active_meta(flashed_name="old", flashed_at="earlier")

    def store(self) -> ConfigStore:
        return ConfigStore(self.paths.config_dir)

    def marker(self) -> tuple[str, bool]:
        return self.store().get_flashed_name(), bool(self.store().get_flashed_at())

    def data(self) -> dict:
        return {
            "firmware": {"source_dir": self.source, "build_dir": "build"},
            "boards": {
                board: {"firmware_target": board, "serial_id": serial}
                for board, serial in self.serials.items()
            },
        }

    def record(self, event: str) -> None:
        self.events.append(event)
        if event in self.during:
            self.seen.append(self.during[event]())
        if event in self.failing:
            raise RuntimeError(f"{event} broke")

    def build_command(self, *, cmd: list[str], board: str, **_kwargs) -> None:
        self.record(f"build {board}" if cmd[0] == "make" else cmd[0])
        (self.build_dir / f"{board}.uf2").touch()

    def flash_command(self, *, board: str, **_kwargs) -> None:
        assert self.marker() == ("", False), "marker still set during a write"
        self.record(f"flash {board}")

    def progress(self, **kwargs) -> None:
        self.feedback.append(kwargs)
        if self.feedback_failing_on and self.feedback_failing_on in kwargs["detail"]:
            raise RuntimeError("feedback lost")

    def reload(self) -> tuple[bool, str]:
        self.progress(phase="reload", progress=0.0, detail="restarting")
        self.record("reload")
        return self.reload_answer

    def run(self, **flags):
        return execute.run_pipeline(
            PipelineRequest(**flags),
            paths=self.paths,
            config_store=self.store(),
            progress=self.progress,
            reload=self.reload,
            wait_uptime=lambda topic, timeout: self.uptime(topic, timeout),
            build_timeout_seconds=1,
            log_error=lambda _msg: None,
            cancelled=lambda: self.cancel_on in self.events,
            active_backend=self.active_backend,
        )


def install_fakes(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_command(*_args, **_kwargs):
        raise AssertionError("a test tried to run a real command")

    monkeypatch.setattr(subprocess, "Popen", no_command)
    monkeypatch.setenv("LUCY_PIPELINE_FLASH_POST_LOAD_DELAY_SEC", "0")
    monkeypatch.setattr(execute, "validate_schema", lambda _text: rig.data())
    monkeypatch.setattr(execute, "urdf_crosscheck", lambda *a: ValidationReport([], []))
    monkeypatch.setattr(execute, "require_firmware_limits", lambda *a: None)
    monkeypatch.setattr(backend_stack, "is_installed", lambda _backend: True)
    monkeypatch.setattr(render_phase, "generate_firmware", lambda *a, **k: None)
    monkeypatch.setattr(
        render_phase,
        "run_backend_stack",
        lambda backend, *a, **k: rig.record(f"{backend} files"),
    )
    monkeypatch.setattr(
        render_phase, "install_firmware_outputs", lambda *a: rig.record("tables")
    )
    monkeypatch.setattr(build, "_run_command", rig.build_command)
    monkeypatch.setattr(flash, "_run_command", rig.flash_command)
    monkeypatch.setattr(
        flash, "_wait_for_usb_serial", lambda serial, _timeout: rig.usb_ready(serial)
    )


def run_pipeline_at(root: Path, config: str, source: str, flags: dict[str, Any]):
    with pytest.MonkeyPatch.context() as monkeypatch:
        rig = Rig(root, config, source)
        install_fakes(rig, monkeypatch)
        return rig.run(**flags).message


def die_during(root: Path, event: str) -> None:
    with pytest.MonkeyPatch.context() as monkeypatch:
        rig = Rig(root)
        install_fakes(rig, monkeypatch)
        rig.during[event] = lambda: os._exit(9)
        rig.run()


def change(config_dir: Path, method: str, *args: str) -> str:
    try:
        getattr(ConfigStore(config_dir), method)(*args)
    except LockBusy as busy:
        return str(busy)
    return "done"


def prepare(config_dir: Path, robot_root: Path) -> str:
    return prepare_config_dir("r", robot_root, str(config_dir)).name

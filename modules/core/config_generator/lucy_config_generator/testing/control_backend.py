# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path
from typing import Any
from typing import Callable
from typing import Sequence

import pytest
import yaml

from .reference_files import check_reference
from .reference_files import run_folder_summary
from .user_folders import folder_tokens
from ..data_dir import hardware_dir
from ..definition import seeded_text

Main = Callable[[Sequence[str]], int]
Edit = Callable[[dict[str, Any]], object]


def robot_config(robot_root: Path, edit: Edit = lambda data: None) -> str:
    definition = robot_root / "config" / "robot_definition.yaml"
    text = seeded_text(robot_root.name, definition.read_text(encoding="utf-8"))
    data = yaml.safe_load(text)
    edit(data)
    return yaml.safe_dump(data, sort_keys=False)


def calibrate(data: dict[str, Any]) -> None:
    data["calibration"] = {"homing_offsets": {}}
    for actuator in data["actuators"]:
        actuator.update(offset=0.0, limit_min=-0.1, limit_max=0.1, default=0.0)


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run_stack(main: Main, robot_root: Path, run_dir: Path, *options: object) -> int:
    return main([str(robot_root), str(run_dir), *map(str, options)])


def _files(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def _robots(repository: Path) -> list[Path]:
    manifests = repository.glob("modules/robots/*/package.xml")
    return sorted(manifest.parent for manifest in manifests)


class ControlBackendTests:
    backend: str
    main: Main
    repository: Path
    robot_root: Path
    references: Path

    def pytest_generate_tests(self, metafunc: pytest.Metafunc) -> None:
        if "any_robot" in metafunc.fixturenames:
            robots = _robots(self.repository)
            metafunc.parametrize("any_robot", robots, ids=[r.name for r in robots])

    def test_generated_files_match_the_reference(self, any_robot, tmp_path):
        run_dir = tmp_path / "run"
        assert run_stack(self.main, any_robot, run_dir) == 0
        tokens = folder_tokens(tmp_path, run_dir, self.repository)
        reference = self.references / f"{any_robot.name}.{self.backend}.txt"
        check_reference(run_folder_summary(run_dir, tokens), reference)

    def test_every_robot_has_a_reference_and_no_other_exists(self):
        robots = _robots(self.repository)
        assert robots
        expected = {f"{robot.name}.{self.backend}.txt" for robot in robots}
        assert {path.name for path in self.references.iterdir()} == expected

    def test_a_given_configuration_replaces_the_active_one(self, tmp_path):
        active = hardware_dir(self.robot_root.name) / "active.yaml"
        write_text(active, robot_config(self.robot_root))
        text = robot_config(
            self.robot_root,
            lambda data: data["controller_manager"].update(update_rate=37),
        )
        given = write_text(tmp_path / "given.yaml", text)
        run_dir = tmp_path / "run"
        assert run_stack(self.main, self.robot_root, run_dir) == 0
        assert b"update_rate: 37" not in _files(run_dir)["controllers.yaml"]
        assert run_stack(self.main, self.robot_root, run_dir, "--config", given) == 0
        files = _files(run_dir)
        assert b"update_rate: 37" in files["controllers.yaml"]
        assert files["source.yaml"] == given.read_bytes()

    def test_an_invalid_configuration_keeps_the_previous_run_folder(
        self, tmp_path, capsys
    ):
        run_dir = tmp_path / "run"
        assert run_stack(self.main, self.robot_root, run_dir) == 0
        before = _files(run_dir)
        broken = robot_config(
            self.robot_root, lambda data: data["actuators"][0].update(board="nowhere")
        )
        given = write_text(tmp_path / "given.yaml", broken)
        assert run_stack(self.main, self.robot_root, run_dir, "--config", given) == 1
        assert "nowhere" in capsys.readouterr().err
        assert _files(run_dir) == before

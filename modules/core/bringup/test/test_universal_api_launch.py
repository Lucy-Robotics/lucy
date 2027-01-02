# Copyright 2026-2027 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

from launch import LaunchDescription
from launch import LaunchService
from launch.actions import ExecuteProcess
from launch.actions import OpaqueFunction
from launch.actions import TimerAction
import pytest

_MODULE = Path(__file__).resolve().parents[1] / "launch" / "universal_api.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("universal_api", _MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_api_listens_on_9180_by_default(mod):
    assert mod.lucy_api_port({}) == 9180


def test_port_api_moves_the_api(mod):
    assert mod.lucy_api_port({"PORT_API": "9181"}) == 9181


def test_the_api_stays_off_when_lucy_api_is_not_installed(mod, monkeypatch):
    monkeypatch.setattr(mod, "lucy_api_executable", lambda: None)
    actions = mod.start_lucy_api(None)
    assert [type(a).__name__ for a in actions] == ["LogInfo"]


@pytest.mark.parametrize(
    "platform, name", [("win32", "lucy-api.exe"), ("linux", "lucy-api")]
)
def test_the_api_starts_the_executable_of_the_platform(
    mod, monkeypatch, tmp_path, platform, name
):
    (tmp_path / "lib" / "lucy_api").mkdir(parents=True)
    (tmp_path / "lib" / "lucy_api" / name).touch()
    monkeypatch.setattr(mod.sys, "platform", platform)
    monkeypatch.setattr(mod, "get_package_prefix", lambda _package: str(tmp_path))
    assert mod.lucy_api_executable() == tmp_path / "lib" / "lucy_api" / name
    node = mod.start_lucy_api(None)[1]
    assert node.node_executable == name


@pytest.mark.parametrize(
    "panel, seconds, goes_on", [("panel", 10.0, False), (None, 2.0, True)]
)
def test_an_api_that_exits_stops_the_launch_only_when_it_serves_the_panel(
    mod, monkeypatch, panel, seconds, goes_on
):
    def exits_at_once(on_exit=None, **_):
        return ExecuteProcess(
            cmd=[sys.executable, "-c", "raise SystemExit(1)"], on_exit=on_exit
        )

    monkeypatch.delenv("LUCY_PANEL_DIR", raising=False)
    if panel:
        monkeypatch.setenv("LUCY_PANEL_DIR", panel)
    monkeypatch.setattr(mod, "lucy_api_executable", lambda: Path("lucy-api"))
    monkeypatch.setattr(mod, "Node", exits_at_once)
    still_runs = []
    note = OpaqueFunction(function=lambda _context: still_runs.append(True))
    service = LaunchService()
    service.include_launch_description(
        LaunchDescription(
            [*mod.start_lucy_api(None), TimerAction(period=seconds, actions=[note])]
        )
    )
    service.run()
    assert bool(still_runs) is goes_on

# Copyright 2026 Lucy Robotics Team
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

import pytest

_MODULE = Path(__file__).resolve().parents[1] / "launch" / "universal_api.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("universal_api", _MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_api_port_follows_the_default_rosbridge_port(mod):
    assert mod.lucy_api_port({}) == 9180


def test_each_instance_gets_the_api_port_beside_its_rosbridge_port(mod):
    assert mod.lucy_api_port({"PORT_ROSBRIDGE": "9091"}) == 9181


def test_lucy_api_port_overrides_the_rosbridge_rule(mod):
    assert (
        mod.lucy_api_port({"LUCY_API_PORT": "7000", "PORT_ROSBRIDGE": "9091"}) == 7000
    )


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

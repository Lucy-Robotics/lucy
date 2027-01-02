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

import importlib.util
from pathlib import Path

from launch.actions import IncludeLaunchDescription, LogInfo

LAUNCH = Path(__file__).parents[1] / "launch" / "webcam.launch.py"


def _webcam(monkeypatch, device):
    spec = importlib.util.spec_from_file_location("webcam_launch", LAUNCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "DEVICE", device)
    monkeypatch.setattr(
        module, "get_package_share_directory", lambda _: str(device.parent)
    )
    return module.generate_launch_description().entities


def test_a_plugged_camera_starts_on_any_backend(monkeypatch, tmp_path):
    device = tmp_path / "camera"
    device.touch()
    [camera] = _webcam(monkeypatch, device)
    assert isinstance(camera, IncludeLaunchDescription)


def test_a_missing_camera_is_logged_instead_of_started(monkeypatch, tmp_path):
    [log] = _webcam(monkeypatch, tmp_path / "missing")
    assert isinstance(log, LogInfo)

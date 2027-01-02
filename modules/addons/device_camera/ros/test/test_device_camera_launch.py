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

import pytest

LAUNCH = Path(__file__).resolve().parents[1] / "launch" / "device_camera.launch.py"


@pytest.fixture(scope="module")
def launch_file():
    spec = importlib.util.spec_from_file_location("device_camera_launch", LAUNCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "platform, camera",
    [("linux", "/dev/video0"), ("darwin", "0"), ("win32", "0")],
)
def test_linux_opens_v4l2_and_other_systems_their_camera_0(
    launch_file, platform, camera
):
    assert launch_file.system_camera(platform) == camera


def test_the_camera_publishes_on_its_own_node_and_topic(launch_file):
    from launch import LaunchContext

    (node,) = launch_file.generate_launch_description().entities
    node._perform_substitutions(LaunchContext())

    assert node.node_package == "camera_ros"
    assert node.node_name.endswith("/device_camera")
    assert node.expanded_remapping_rules == [("ext_camera/jpg", "/device_camera/jpg")]

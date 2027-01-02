# Copyright 2025-2027 Lucy Robotics Team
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

"""Generate URDF with xacro (no Gazebo / ROS nodes). Uses install share when available."""
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from xacro_helper import run_xacro

_PKG = "so_arm101_urdf"
_JOINTS = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw")


def _package_root() -> Path:
    try:
        from ament_index_python.packages import get_package_share_directory

        share = Path(get_package_share_directory(_PKG))
        # An install from before robot_definition.yaml is stale: use the sources.
        if (share / "config" / "robot_definition.yaml").is_file():
            return share
    except Exception:
        pass
    return Path(__file__).resolve().parents[1]


def _xacro(root: Path, *extra: str):
    urdf = root / "description" / "urdf" / "robot.urdf.xacro"
    assert (
        urdf.is_file()
    ), f"missing {urdf}, colcon build {_PKG} to install description/"
    return run_xacro([str(urdf), f"base_path:={root / 'description'}", *extra])


@pytest.fixture
def generated(tmp_path: Path, monkeypatch):
    """Generate the cache from the robot definition, as a launch does."""
    data_dir = pytest.importorskip("lucy_config_generator.data_dir")
    definition = pytest.importorskip("lucy_config_generator.definition")
    emulator = pytest.importorskip("lucy_emulator.generated")
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    root = _package_root()
    config_dir = data_dir.resolve_config_dir(_PKG)
    # Generating runs xacro too: skip, like run_xacro, when it is not installed.
    run_xacro(["--version"])
    source = definition.generation_source(config_dir, root, _PKG)
    return root, emulator.ensure_emulator_files(source, config_dir, root).folder


def test_xacro_bare_description_needs_no_generated_files():
    r = _xacro(_package_root())
    assert r.returncode == 0, r.stderr + r.stdout
    for joint in _JOINTS:
        assert f'name="{joint}"' in r.stdout
    assert "<ros2_control" not in r.stdout


def test_tcp_is_fixed_to_the_still_jaw():
    r = _xacro(_package_root())
    assert r.returncode == 0, r.stderr + r.stdout
    robot = ET.fromstring(r.stdout)
    tcp = robot.find("lucy_tcp").get("link")
    joint = next(
        j for j in robot.iterfind("joint") if j.find("child").get("link") == tcp
    )
    assert joint.get("type") == "fixed"
    assert joint.find("parent").get("link") == "gripper"


def test_xacro_emulator(generated):
    root, folder = generated
    r = _xacro(
        root,
        f"ros2_control_dir:={folder}",
        "ros2_control_file:=emulator.xacro",
        f"controller_config:={folder / 'controllers.yaml'}",
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "<ros2_control" in r.stdout
    assert "lucy_emulator_control/EmulatorSystem" in r.stdout
    for joint in _JOINTS:
        assert f'name="{joint}"' in r.stdout

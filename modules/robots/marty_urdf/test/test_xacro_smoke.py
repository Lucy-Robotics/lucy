# Copyright 2025 Lucy Robotics Team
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
import yaml

from xacro_helper import run_xacro

_PKG = "marty_urdf"
_ENTRY = "marty.urdf.xacro"
TAGGED_FIXED_LINKS = {
    "side_panel_left": "arm_left_joint",
    "side_panel_right": "arm_right_joint",
    "hip_left": "leg_left_thigh_joint",
    "hip_right": "leg_right_thigh_joint",
    "leg_left_twist_upper": "leg_left_twist_joint",
    "leg_right_twist_upper": "leg_right_twist_joint",
    "leg_left_knee_lower": "leg_left_shin_joint",
    "leg_right_knee_lower": "leg_right_shin_joint",
    "leg_left_knee_upper": "leg_left_twist_joint",
    "leg_right_knee_upper": "leg_right_twist_joint",
    "hand_left": "arm_left_joint",
    "hand_right": "arm_right_joint",
}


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


def _marty_paths() -> tuple[Path, Path]:
    description = _package_root() / "description"
    return description / "urdf" / _ENTRY, description


def _actuator_joints() -> list[str]:
    definition = _package_root() / "config" / "robot_definition.yaml"
    data = yaml.safe_load(definition.read_text(encoding="utf-8"))
    return [a["urdf_joint"] for a in data["actuators"]]


def _xacro(root: Path, *extra: str):
    urdf = root / "description" / "urdf" / _ENTRY
    assert urdf.is_file(), f"missing {urdf}, colcon build {_PKG} to install description/"
    return run_xacro([str(urdf), f"base_path:={root / 'description'}", *extra])


@pytest.fixture
def generated(tmp_path: Path, monkeypatch):
    """Generate the cache from the robot definition, as a launch does."""
    data_dir = pytest.importorskip("lucy_config_generator.data_dir")
    ensure = pytest.importorskip("lucy_config_generator.ensure")
    monkeypatch.setenv("LUCY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LUCY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("LUCY_CONFIG_DIR", raising=False)
    root = _package_root()
    config_dir = data_dir.resolve_config_dir(_PKG)
    # Generating runs xacro too: skip, like run_xacro, when it is not installed.
    run_xacro(["--version"])
    return root, ensure.ensure_generated(config_dir, root)


def test_xacro_bare_description_needs_no_generated_files():
    r = _xacro(_package_root(), "use_gazebo_sim:=false")
    assert r.returncode == 0, r.stderr + r.stdout
    for joint in _actuator_joints():
        assert f'name="{joint}"' in r.stdout
    assert "<ros2_control" not in r.stdout


def test_xacro_real_mode(generated):
    root, files = generated
    r = _xacro(
        root,
        f"ros2_control_dir:={files.ros2_control_dir}",
        f"ros2_control_file:={files.ros2_control_xacro.name}",
        f"controller_config:={files.controllers_yaml}",
        "use_gazebo_sim:=false",
        "use_mock_hardware:=true",
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "<ros2_control" in r.stdout
    for joint in _actuator_joints():
        assert f'<joint name="{joint}"' in r.stdout


def test_xacro_gazebo_mode(generated):
    root, files = generated
    r = _xacro(
        root,
        f"ros2_control_dir:={files.ros2_control_dir}",
        f"controller_config:={files.controllers_yaml}",
        "use_gazebo_sim:=true",
        "use_mock_hardware:=false",
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert "gz_ros2_control" in r.stdout or "GazeboSimSystem" in r.stdout


def _expanded_urdf() -> str:
    r = _xacro(_package_root(), "use_gazebo_sim:=false")
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def test_housings_and_mimic_links_tag_their_visual_with_the_moving_joint():
    robot = ET.fromstring(_expanded_urdf())
    expected = dict(TAGGED_FIXED_LINKS)
    for eye in ("eye_left", "eye_right"):
        for index in range(12):
            expected[f"{eye}_led_{index}"] = "eye_left_joint"
    for joint in robot.findall("joint"):
        mimic = joint.find("mimic")
        if mimic is not None:
            expected.setdefault(joint.find("child").get("link"), mimic.get("joint"))
    tagged = {
        link.get("name"): link.find("visual").get("joint")
        for link in robot.findall("link")
        if link.find("visual") is not None and link.find("visual").get("joint")
    }
    assert tagged == expected


def test_each_eye_has_twelve_leds_with_own_material():
    urdf = _expanded_urdf()
    for eye in ("eye_left", "eye_right"):
        for index in range(12):
            led = f"{eye}_led_{index}"
            assert f'<link name="{led}">' in urdf
            assert f'<parent link="{eye}"/>' in urdf
            assert f'<material name="{led}_off">' in urdf
    assert '<link name="eye_left_led_12">' not in urdf


def test_unlit_leds_are_flat_and_invisible():
    robot = ET.fromstring(_expanded_urdf())
    led = next(link for link in robot.findall("link") if link.get("name") == "eye_left_led_0")
    visual = led.find("visual")
    assert visual.find("geometry/cylinder") is not None
    assert float(visual.find("geometry/cylinder").get("length")) < 0.001
    assert visual.find("material/color").get("rgba").split()[3] == "0"


def test_the_servo_gears_follow_the_arms_at_the_gear_ratio():
    robot = ET.fromstring(_expanded_urdf())
    joints = {j.get("name"): j for j in robot.findall("joint")}
    for side in ("left", "right"):
        assert joints[f"arm_{side}_joint"].find("mimic") is None
        mimic = joints[f"arm_servo_gear_{side}_joint"].find("mimic")
        assert mimic.get("joint") == f"arm_{side}_joint"
        assert float(mimic.get("multiplier")) == pytest.approx(-1 / 1.307692308)

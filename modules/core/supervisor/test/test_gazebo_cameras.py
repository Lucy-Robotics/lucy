from lucy_control_supervisor import gazebo_cameras
from lucy_control_supervisor.gazebo_cameras import sim_camera_topics
import pytest


def test_only_simulated_cameras_with_both_topics_get_a_compressor():
    cameras = [
        {"topic": " /head/image ", "compressed_topic": "/head/jpeg", "link": "head"},
        {
            "topic": "/world/image",
            "compressed_topic": "/world/jpeg",
            "external": True,
            "sim_gz_topic": "/gz/world",
        },
        {"topic": "/ext/image", "compressed_topic": "/ext/jpeg", "external": True},
        {"topic": "/nolink/image", "compressed_topic": "/nolink/jpeg"},
        {"topic": "/raw/only", "link": "x"},
        {"topic": " ", "compressed_topic": "/blank", "link": "x"},
        "not a camera",
    ]
    assert sim_camera_topics({"cameras": cameras}) == [
        ("/head/image", "/head/jpeg"),
        ("/world/image", "/world/jpeg"),
    ]
    assert sim_camera_topics({"cameras": "none"}) == []


@pytest.mark.parametrize("ros_distro", ["jazzy", "humble"])
def test_the_compressor_republishes_the_raw_image_on_the_compressed_topic(
    monkeypatch, ros_distro
):
    monkeypatch.setattr(gazebo_cameras, "Node", lambda **node: node)
    node = gazebo_cameras.camera_compressor(ros_distro, "/head/image", "/head/jpeg")
    assert node["name"] == "camera_compressor_head_jpeg"
    assert node["remappings"] == [
        ("in", "/head/image"),
        ("out/compressed", "/head/jpeg"),
    ]
    transports = node.get("arguments") or [
        node["parameters"][0]["in_transport"],
        node["parameters"][0]["out_transport"],
    ]
    assert transports == ["raw", "compressed"]

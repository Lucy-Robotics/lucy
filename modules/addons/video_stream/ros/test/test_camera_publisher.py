#!/usr/bin/env python3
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

import json
import os
import sys
from unittest.mock import MagicMock
from unittest.mock import patch

import cv2
import numpy as np
import pytest
import rclpy
from rclpy.parameter import Parameter
from rclpy.time import Time
from std_srvs.srv import SetBool

# Add scripts directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))


@pytest.fixture
def expect_destroyed():
    """Check, once rclpy is shut down, the nodes a test adds to this list."""
    nodes = []
    yield nodes
    assert nodes
    assert [list(node.publishers) for node in nodes] == [[] for _ in nodes]


@patch("subprocess.run")
def test_a_node_is_destroyed_with_its_test(
    mock_subprocess, expect_destroyed, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    mock_subprocess.return_value.stdout = ""
    node = CameraPublisher()
    assert list(node.publishers)
    expect_destroyed.append(node)


class TestCameraPublisher:
    """Unit tests for CameraPublisher node."""

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_camera_detection_webcamproduct(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test that camera is detected by webcamproduct name."""
        from camera_publisher import CameraPublisher

        # Mock v4l2-ctl output
        mock_subprocess.return_value.returncode = 0
        mock_subprocess.return_value.stdout = """NVIDIA Tegra Video Input Device (platform:tegra-camrtc-ca):
        /dev/media0

webcamproduct: usb-webcam (usb-3610000.usb-4.1.2.2):
        /dev/video6
        /dev/video7
        /dev/media3
"""

        # Mock VideoCapture
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()

        assert node.camera_device == "/dev/video6"
        mock_videocapture.assert_not_called()
        topic_name = node.jpg_pub.topic_name
        assert topic_name == "/ext_camera/jpg" or topic_name == "ext_camera/jpg"

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_camera_detection_fallback(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test fallback to default device when camera not found."""
        from camera_publisher import CameraPublisher

        # Mock v4l2-ctl output without webcamproduct
        mock_subprocess.return_value.returncode = 0
        mock_subprocess.return_value.stdout = """NVIDIA Tegra Video Input Device:
        /dev/video0
"""

        # Mock VideoCapture
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()

        # Should use default device
        assert node.camera_device == "/dev/video0"

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_camera_detection_nonzero_exit_code(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test that camera detection works even when v4l2-ctl returns non-zero."""
        from camera_publisher import CameraPublisher

        # Mock v4l2-ctl with non-zero return code but valid stdout
        # This simulates the real behavior where v4l2-ctl returns 1 if it
        # can't open /dev/video0, but still lists available devices
        mock_subprocess.return_value.returncode = 1
        mock_subprocess.return_value.stdout = """NVIDIA Tegra Video Input Device (platform:tegra-camrtc-ca):
        /dev/media0

webcamproduct: usb-webcam (usb-3610000.usb-4.1.2.2):
        /dev/video6
        /dev/video7
        /dev/media3
"""

        # Mock VideoCapture
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()

        # Should still detect the camera despite non-zero return code
        assert node.camera_device == "/dev/video6"
        mock_videocapture.assert_not_called()

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_camera_detection_no_output(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test fallback when v4l2-ctl produces no output."""
        from camera_publisher import CameraPublisher

        # Mock v4l2-ctl with no output (truly unavailable)
        mock_subprocess.return_value.returncode = 1
        mock_subprocess.return_value.stdout = ""

        # Mock VideoCapture
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()

        # Should fall back to default device when no output
        assert node.camera_device == "/dev/video0"

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_start_streaming_service(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test start_streaming service."""
        from camera_publisher import CameraPublisher

        # Mock subprocess and VideoCapture
        mock_subprocess.return_value.returncode = 0
        mock_subprocess.return_value.stdout = (
            "webcamproduct: usb-webcam:\n        /dev/video6\n"
        )
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()
        node.is_streaming = False

        request = SetBool.Request()
        request.data = True
        response = node.start_streaming_callback(request, SetBool.Response())

        assert response.success is True
        assert node.is_streaming is True
        assert "started" in response.message.lower()

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_stop_streaming_service(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test stop_streaming service."""
        from camera_publisher import CameraPublisher

        # Mock subprocess and VideoCapture
        mock_subprocess.return_value.returncode = 0
        mock_subprocess.return_value.stdout = (
            "webcamproduct: usb-webcam:\n        /dev/video6\n"
        )
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()
        node.is_streaming = True
        node.timer = MagicMock()

        request = SetBool.Request()
        request.data = True
        response = node.stop_streaming_callback(request, SetBool.Response())

        assert response.success is True
        assert node.is_streaming is False
        assert "stopped" in response.message.lower()

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_the_camera_is_open_only_while_the_topic_has_a_subscriber(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        from camera_publisher import CameraPublisher

        mock_subprocess.return_value.stdout = ""
        node = CameraPublisher()
        node.get_clock = MagicMock()

        def watch_at(seconds, viewers):
            node.get_clock.return_value.now.return_value = Time(seconds=seconds)
            watched(node, viewers)

        watch_at(100.0, 0)
        mock_videocapture.assert_not_called()
        watch_at(101.0, 1)
        mock_videocapture.assert_called_once()
        watch_at(102.0, 0)
        assert node.cap is not None
        watch_at(103.0, 0)
        assert node.cap is None
        assert node.timer is None
        mock_videocapture.return_value.release.assert_called_once()

        node.stop_streaming_callback(SetBool.Request(), SetBool.Response())
        watch_at(104.0, 1)
        mock_videocapture.assert_called_once()

    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_topic_name_ext_camera(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown
    ):
        """Test that topic name is ext_camera/jpg."""
        from camera_publisher import CameraPublisher

        # Mock subprocess and VideoCapture
        mock_subprocess.return_value.returncode = 0
        mock_subprocess.return_value.stdout = (
            "webcamproduct: usb-webcam:\n        /dev/video6\n"
        )
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_videocapture.return_value = mock_cap

        node = CameraPublisher()

        # Topic name may have leading slash
        topic_name = node.jpg_pub.topic_name
        assert topic_name == "/ext_camera/jpg" or topic_name == "ext_camera/jpg"

    @pytest.mark.parametrize("fps, expected", [(30.0, 30), (15.0, 15)])
    @patch("cv2.VideoCapture")
    @patch("subprocess.run")
    def test_the_camera_jpeg_is_published_as_is_at_the_asked_rate(
        self, mock_subprocess, mock_videocapture, rclpy_init_shutdown, fps, expected
    ):
        """One second of a 30 fps camera, with jitter: no frame is skipped by accident."""
        from camera_publisher import CameraPublisher

        mock_subprocess.return_value.stdout = ""
        jpeg = b"\xff\xd8 picture"
        mock_cap = mock_videocapture.return_value
        mock_cap.read.return_value = (True, np.frombuffer(jpeg, np.uint8))
        node = CameraPublisher()
        watched(node)
        node.target_fps = fps
        node.is_streaming = True
        node.jpg_pub = MagicMock()
        node.get_clock = MagicMock()
        for frame in range(30):
            jitter = 0.004 if frame % 2 else -0.004
            now = 100.0 + frame / 30 + jitter
            node.get_clock.return_value.now.return_value = Time(seconds=now)
            node.publish_frame()

        published = [call.args[0] for call in node.jpg_pub.publish.call_args_list]
        assert len(published) == expected
        assert bytes(published[0].data) == jpeg


def camera_granting(*granted):
    def open_camera(device, backend):
        cap = MagicMock()
        asked = {}
        cap.set.side_effect = asked.__setitem__

        def given(prop):
            size = (asked[cv2.CAP_PROP_FRAME_WIDTH], asked[cv2.CAP_PROP_FRAME_HEIGHT])
            size = size if size in granted else granted[0]
            return float(size[prop == cv2.CAP_PROP_FRAME_HEIGHT])

        cap.get.side_effect = given
        return cap

    return open_camera


def watched(node, viewers=1):
    with patch.object(node.jpg_pub, "get_subscription_count", return_value=viewers):
        node.watch_viewers()


def published_frame_size(node):
    return json.loads(node.frame_size_pub.publish.call_args.args[0].data)


@patch("camera_publisher.mjpeg_frame_sizes", return_value=[(1920, 1080), (640, 480)])
@patch("cv2.VideoCapture", side_effect=camera_granting((1920, 1080), (640, 480)))
@patch("subprocess.run")
def test_a_new_size_reopens_the_camera_and_is_announced(
    mock_subprocess, mock_videocapture, mock_sizes, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    mock_subprocess.return_value.stdout = ""
    node = CameraPublisher()
    watched(node)
    node.frame_size_pub = MagicMock()
    result = node.set_parameters_atomically(
        [Parameter("width", value=640), Parameter("height", value=480)]
    )

    assert result.successful
    assert (node.width, node.height) == (640, 480)
    assert node.get_parameter("width").value == 640
    assert mock_videocapture.call_count == 2
    assert published_frame_size(node) == {
        "topic": "/ext_camera/jpg",
        "width": 640,
        "height": 480,
        "sizes": [[1920, 1080], [640, 480]],
    }


@patch("camera_publisher.mjpeg_frame_sizes", return_value=[(1920, 1080), (640, 480)])
@patch("cv2.VideoCapture", side_effect=camera_granting((1920, 1080), (640, 480)))
@patch("subprocess.run")
def test_a_size_asked_while_the_camera_is_closed_is_used_when_it_opens(
    mock_subprocess, mock_videocapture, mock_sizes, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    mock_subprocess.return_value.stdout = ""
    node = CameraPublisher()
    node.frame_size_pub = MagicMock()
    result = node.set_parameters_atomically(
        [Parameter("width", value=640), Parameter("height", value=480)]
    )

    assert result.successful
    mock_videocapture.assert_not_called()
    assert published_frame_size(node)["width"] == 640
    watched(node)
    assert node.active_size() == (640, 480)


@patch("camera_publisher.mjpeg_frame_sizes", return_value=[])
@patch("cv2.VideoCapture", side_effect=camera_granting((1920, 1080)))
@patch("subprocess.run")
def test_a_refused_size_brings_the_previous_one_back(
    mock_subprocess, mock_videocapture, mock_sizes, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    mock_subprocess.return_value.stdout = ""
    node = CameraPublisher()
    watched(node)
    node.frame_size_pub = MagicMock()
    result = node.set_parameters_atomically(
        [Parameter("width", value=1234), Parameter("height", value=567)]
    )

    assert not result.successful
    assert "gave 1920x1080 for 1234x567, kept 1920x1080" in result.reason
    assert (node.width, node.height) == (1920, 1080)
    assert node.get_parameter("width").value == 1920
    assert mock_videocapture.call_count == 3
    assert published_frame_size(node)["width"] == 1920


@patch("cv2.VideoCapture")
@patch("subprocess.run")
def test_other_parameters_leave_the_camera_open(
    mock_subprocess, mock_videocapture, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    mock_subprocess.return_value.stdout = ""
    node = CameraPublisher()
    watched(node)
    result = node.set_parameters_atomically([Parameter("fps", value=15.0)])

    assert result.successful
    mock_videocapture.assert_called_once()


@patch("camera_publisher.mjpeg_frame_sizes")
@patch("cv2.VideoCapture")
@patch("subprocess.run")
def test_a_system_camera_index_is_opened_by_opencv_and_its_frames_encoded(
    mock_subprocess, mock_videocapture, mock_sizes, rclpy_init_shutdown
):
    from camera_publisher import CameraPublisher

    rclpy.shutdown()
    rclpy.init(args=["--ros-args", "-p", "device:='0'"])
    mock_videocapture.return_value.read.return_value = (
        True,
        np.zeros((4, 6, 3), np.uint8),
    )
    node = CameraPublisher()
    watched(node)
    node.jpg_pub = MagicMock()
    node.publish_frame()

    mock_videocapture.assert_called_once_with(0)
    mock_subprocess.assert_not_called()
    mock_sizes.assert_not_called()
    assert node.sizes == []
    data = np.frombuffer(bytes(node.jpg_pub.publish.call_args.args[0].data), np.uint8)
    assert cv2.imdecode(data, cv2.IMREAD_COLOR).shape == (4, 6, 3)

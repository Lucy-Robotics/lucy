#!/usr/bin/env python3
# Copyright 2024 Lucy Robotics Team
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

import cv2
from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy
from rclpy.qos import QoSProfile
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import Int32
from std_msgs.msg import String
from std_srvs.srv import SetBool
from v4l2_frame_sizes import mjpeg_frame_sizes

FPS = 10.0
CAMERA_DEVICE = "/dev/video0"
CAMERA_FPS = 30
# A frame may come this much early (s): without it 30 fps out of a 30 fps camera skips half.
FRAME_JITTER = 0.01
RETRY_PERIOD = 1.0
UNPLUGGED_LOG_PERIOD = 60.0
JPEG_START = b"\xff\xd8"
LATCHED = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)


class CameraPublisher(Node):
    """
    Zero-copy MJPEG camera publisher.

    Publishes compressed JPEG images from camera with zero CPU transcoding overhead.
    Supports service-based streaming control (start_streaming/stop_streaming).
    Automatically activates when clients are detected and pauses when no clients are present.
    Listens to /lucy/client_count topic for automatic activation/deactivation.
    """

    def __init__(self):
        super().__init__("camera_publisher")

        self.declare_parameter("fps", FPS)
        self.declare_parameter("device", CAMERA_DEVICE)
        self.width = self.declare_parameter("width", 1920).value
        self.height = self.declare_parameter("height", 1080).value
        self.declare_parameter("vendor_id", "")
        self.declare_parameter("product_id", "")
        self.declare_parameter("serial_number", "")

        # Get parameter values
        self.target_fps = self.get_parameter("fps").get_parameter_value().double_value
        self.camera_device = (
            self.get_parameter("device").get_parameter_value().string_value
        )
        self.vendor_id = (
            self.get_parameter("vendor_id").get_parameter_value().string_value
        )
        self.product_id = (
            self.get_parameter("product_id").get_parameter_value().string_value
        )
        self.serial_number = (
            self.get_parameter("serial_number").get_parameter_value().string_value
        )
        self.system_camera = self.camera_device.isdigit()

        # Find camera by vendor ID/serial if provided, or by default look for
        # "webcamproduct: usb-webcam". If no specific ID provided, try to find
        # the external webcam by name
        if self.system_camera:
            self.get_logger().info(f"Using system camera {self.camera_device}")
        elif self.vendor_id or self.product_id or self.serial_number:
            detected_device = self.find_camera_by_id(
                self.vendor_id, self.product_id, self.serial_number
            )
            if detected_device:
                self.camera_device = detected_device
                self.get_logger().info(f"Found camera by ID: {self.camera_device}")
            else:
                self.get_logger().warn(
                    f"Could not find camera by ID, using device path: "
                    f"{self.camera_device}"
                )
        else:
            # Default: try to find the external webcam by name
            detected_device = self.find_camera_by_id()
            if detected_device:
                self.camera_device = detected_device
                self.get_logger().info(
                    f"Found external camera (webcamproduct: usb-webcam): "
                    f"{self.camera_device}"
                )
            else:
                self.get_logger().info(
                    f"Using default device path: {self.camera_device}"
                )

        self.sizes = [] if self.system_camera else mjpeg_frame_sizes(self.camera_device)
        self.jpg_pub = self.create_publisher(CompressedImage, "ext_camera/jpg", 10)
        self.frame_size_pub = self.create_publisher(String, "~/frame_size", LATCHED)
        self.init_cap()
        self.add_on_set_parameters_callback(self.on_set_parameters)

        # Streaming state
        self.is_streaming = False
        self.client_count = 0
        self.next_publish_at = 0.0
        self.retry_at = 0.0

        # Create timer for frame publishing (will be started/stopped by services)
        self.timer = None

        # Create services for streaming control
        self.create_service(SetBool, "~/start_streaming", self.start_streaming_callback)
        self.create_service(SetBool, "~/stop_streaming", self.stop_streaming_callback)
        # Subscribe to client count for automatic control
        self.create_subscription(
            Int32, "/lucy/client_count", self.client_count_callback, 10
        )

        self.get_logger().info(
            f"Camera publisher node started using device {self.camera_device} "
            f"at {self.target_fps} FPS"
        )

    def start_streaming_callback(self, request, response):
        """Service: Start streaming."""
        if not self.is_streaming:
            self.is_streaming = True
            # Start the timer if not already running
            if self.timer is None:
                self.timer = self.create_timer(0.01, self.publish_frame)  # 100Hz timer
            self.get_logger().info("Streaming started via service")
            response.success = True
            response.message = "Streaming started"
        else:
            response.success = True
            response.message = "Streaming already active"
        return response

    def stop_streaming_callback(self, request, response):
        """Service: Stop streaming."""
        if self.is_streaming:
            self.is_streaming = False
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            self.get_logger().info("Streaming stopped via service")
        response.success = True
        response.message = "Streaming stopped"
        return response

    def start_streaming_internal(self):
        """Start streaming internally."""
        if not self.is_streaming:
            self.is_streaming = True
            if self.timer is None:
                self.timer = self.create_timer(0.01, self.publish_frame)
            self.get_logger().info(
                f"{self.client_count} client(s) detected - starting camera "
                f"streaming on {self.camera_device}"
            )

    def stop_streaming_internal(self):
        """Stop streaming internally."""
        if self.is_streaming:
            self.is_streaming = False
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            self.get_logger().info(
                f"No clients detected - stopping camera streaming on "
                f"{self.camera_device}"
            )

    def client_count_callback(self, msg):
        """Automatically start/stop streaming based on client count."""
        self.client_count = msg.data

        if msg.data > 0 and not self.is_streaming:
            self.start_streaming_internal()
        elif msg.data == 0 and self.is_streaming:
            self.stop_streaming_internal()

    def set_fps(self, fps):
        self.target_fps = max(1.0, min(30.0, fps))
        self.get_logger().info(f"Frame rate set to {self.target_fps} FPS")

    def find_camera_by_id(self, vendor_id=None, product_id=None, serial_number=None):
        """
        Find camera device by vendor ID, product ID, serial number, or by name.

        Uses v4l2-ctl to enumerate devices and match identifiers.
        Specifically looks for "webcamproduct: usb-webcam" to identify the
        external camera. Returns device path (e.g., /dev/video6) or None if
        not found.
        """
        import re
        import subprocess

        try:
            # List all video devices
            result = subprocess.run(
                ["v4l2-ctl", "--list-devices"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            # Check if stdout contains valid device information
            # v4l2-ctl may return non-zero if it can't open /dev/video0,
            # but still provide valid output for other devices
            if not result.stdout or "video" not in result.stdout.lower():
                self.get_logger().warn(
                    "v4l2-ctl not available or no output, using device path"
                )
                return None

            # Parse output to find matching device
            lines = result.stdout.split("\n")
            current_device_name = None
            current_devices = []

            for i, line in enumerate(lines):
                # Check if line contains device name (before device paths)
                if "webcamproduct" in line.lower() or "usb-webcam" in line.lower():
                    # Found the external webcam - extract name
                    current_device_name = line.strip()
                    current_devices = []
                    # Look ahead for device paths
                    for j in range(i + 1, min(i + 5, len(lines))):
                        if "/dev/video" in lines[j]:
                            match = re.search(r"/dev/video\d+", lines[j])
                            if match:
                                current_devices.append(match.group(0))
                    # Return the first video device (usually /dev/video6)
                    if current_devices:
                        self.get_logger().info(
                            f"Found external camera: {current_device_name} "
                            f"at {current_devices[0]}"
                        )
                        return current_devices[0]

                # Check if line contains device path
                elif "/dev/video" in line:
                    # Extract device path
                    match = re.search(r"/dev/video\d+", line)
                    if match:
                        # If we're in a section with a device name, associate it
                        if (
                            current_device_name
                            and "webcamproduct" in current_device_name.lower()
                        ):
                            self.get_logger().info(
                                f"Found external camera device: {match.group(0)}"
                            )
                            return match.group(0)

            # If we have identifiers, try to match via sysfs
            if vendor_id or product_id or serial_number:
                try:
                    # Use sysfs to find matching device
                    import glob
                    import os

                    for video_dev in glob.glob("/dev/video*"):
                        dev_num = video_dev.replace("/dev/video", "")
                        sysfs_path = f"/sys/class/video4linux/video{dev_num}/device"

                        if os.path.exists(sysfs_path):
                            # Check vendor and product IDs
                            vendor_file = os.path.join(sysfs_path, "idVendor")
                            product_file = os.path.join(sysfs_path, "idProduct")

                            if os.path.exists(vendor_file) and vendor_id:
                                with open(vendor_file, "r") as f:
                                    if vendor_id.lower() in f.read().lower():
                                        return video_dev

                            if os.path.exists(product_file) and product_id:
                                with open(product_file, "r") as f:
                                    if product_id.lower() in f.read().lower():
                                        return video_dev
                except Exception as e:
                    self.get_logger().debug(f"Error matching device by ID: {e}")

            # If no match found, return None to use fallback device path
            return None

        except Exception as e:
            self.get_logger().warn(f"Error finding camera by ID: {e}")
            return None

    def init_cap(self):
        if self.system_camera:
            self.cap = cv2.VideoCapture(int(self.camera_device))
        else:
            # V4L2 without conversion hands over the camera's own JPEG: nothing is decoded here.
            self.cap = cv2.VideoCapture(self.camera_device, cv2.CAP_V4L2)
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            self.cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, CAMERA_FPS)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if self.cap.isOpened():
            self.get_logger().info(
                f"Camera on {self.camera_device} opened successfully"
            )
        else:
            self.get_logger().error(
                f"Failed to open camera on {self.camera_device}",
                throttle_duration_sec=UNPLUGGED_LOG_PERIOD,
            )
        self.publish_frame_size()

    def active_size(self):
        return (
            int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )

    def publish_frame_size(self):
        width, height = self.active_size()
        status = {
            "topic": self.jpg_pub.topic_name,
            "width": width,
            "height": height,
            "sizes": self.sizes,
        }
        self.frame_size_pub.publish(String(data=json.dumps(status)))

    def reopen(self, width, height):
        self.cap.release()
        self.width, self.height = width, height
        self.init_cap()
        return self.cap.isOpened() and self.active_size() == (width, height)

    def on_set_parameters(self, parameters):
        asked = {p.name: p.value for p in parameters}
        if "width" not in asked and "height" not in asked:
            return SetParametersResult(successful=True)
        previous = (self.width, self.height)
        size = (asked.get("width", self.width), asked.get("height", self.height))
        if size == previous or self.reopen(*size):
            return SetParametersResult(successful=True)
        got = "{}x{}".format(*self.active_size())
        self.reopen(*previous)
        return SetParametersResult(
            successful=False,
            reason=f"{self.camera_device} gave {got} for {size[0]}x{size[1]}, "
            f"kept {previous[0]}x{previous[1]}",
        )

    def jpeg(self, frame):
        if self.system_camera:
            return cv2.imencode(".jpg", frame)[1].tobytes()
        return frame.tobytes()

    def publish_frame(self):
        now = self.get_clock().now().nanoseconds / 1e9
        if not self.is_streaming or now < self.retry_at:
            return
        # Every frame is read, at the camera's own pace, so the one published is never an old one.
        ret, frame = self.cap.read()
        if not ret or frame is None:
            self.get_logger().error(
                f"Frame read failed on {self.camera_device}, reconnecting camera...",
                throttle_duration_sec=UNPLUGGED_LOG_PERIOD,
            )
            self.cap.release()
            self.init_cap()
            self.retry_at = now + RETRY_PERIOD
            return

        now = self.get_clock().now().nanoseconds / 1e9
        if now + FRAME_JITTER < self.next_publish_at:
            return
        data = self.jpeg(frame)
        if not data.startswith(JPEG_START):
            self.get_logger().error(
                f"{self.camera_device} does not send JPEG", throttle_duration_sec=5.0
            )
            return
        msg = CompressedImage()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.format = "jpeg"
        msg.data = data
        self.jpg_pub.publish(msg)
        period = 1.0 / self.target_fps
        on_schedule = now - self.next_publish_at < period
        self.next_publish_at = (self.next_publish_at if on_schedule else now) + period


def main(args=None):
    rclpy.init(args=args)
    node = CameraPublisher()

    rclpy.spin(node)


if __name__ == "__main__":
    main()

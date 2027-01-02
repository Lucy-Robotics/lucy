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


from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource


# Its /dev/videoN changes when the USB hub restarts.
DEVICE = Path("/dev/v4l/by-id/usb-UGREEN_Camera_UGREEN_Camera_SN0001-video-index0")


def generate_launch_description():
    """USB webcam, 720p at 30 fps: enough to drive, half the bandwidth of 1080p."""
    if not DEVICE.exists():
        return LaunchDescription(
            [LogInfo(msg=f"robocar: the USB camera stays off, {DEVICE} is missing")]
        )
    camera_ros = Path(get_package_share_directory("camera_ros"))
    return LaunchDescription(
        [
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    str(camera_ros / "launch" / "camera.launch.py")
                ),
                launch_arguments={
                    "device": str(DEVICE),
                    "fps": "30.0",
                    "width": "1280",
                    "height": "720",
                }.items(),
            )
        ]
    )

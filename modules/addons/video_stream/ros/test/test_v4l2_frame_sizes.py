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

import errno
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from v4l2_frame_sizes import FRMSIZEENUM  # noqa: E402
from v4l2_frame_sizes import mjpeg_frame_sizes  # noqa: E402
from v4l2_frame_sizes import V4L2_PIX_FMT_MJPEG  # noqa: E402


def camera_listing(kind, *sizes):
    def ioctl(fd, request, query):
        index, pixel_format = FRMSIZEENUM.unpack(query)[:2]
        assert pixel_format == V4L2_PIX_FMT_MJPEG
        if index >= len(sizes):
            raise OSError(errno.EINVAL, "no more sizes")
        query[:] = FRMSIZEENUM.pack(index, pixel_format, kind, *sizes[index], *[0] * 6)

    return ioctl


@patch("os.close")
@patch("os.open", return_value=7)
def test_the_mjpeg_sizes_are_the_ones_the_camera_lists(mock_open, mock_close):
    with patch("fcntl.ioctl", side_effect=camera_listing(1, (1920, 1080), (640, 480))):
        assert mjpeg_frame_sizes("/dev/video0") == [(1920, 1080), (640, 480)]
    mock_close.assert_called_once_with(7)


@patch("os.close")
@patch("os.open", return_value=7)
def test_a_camera_with_a_size_range_offers_no_choice(mock_open, mock_close):
    with patch("fcntl.ioctl", side_effect=camera_listing(3, (1920, 1080))):
        assert mjpeg_frame_sizes("/dev/video0") == []
    mock_close.assert_called_once_with(7)


def test_a_missing_camera_offers_no_choice():
    assert mjpeg_frame_sizes("/dev/no_such_camera") == []

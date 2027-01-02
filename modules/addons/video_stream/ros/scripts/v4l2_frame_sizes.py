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


import os
import struct

VIDIOC_ENUM_FRAMESIZES = 0xC02C564A
V4L2_FRMSIZE_TYPE_DISCRETE = 1
V4L2_PIX_FMT_MJPEG = int.from_bytes(b"MJPG", "little")
FRMSIZEENUM = struct.Struct("=11I")


def mjpeg_frame_sizes(device):
    try:
        fd = os.open(device, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return []
    import fcntl

    sizes = []
    try:
        while True:
            query = bytearray(
                FRMSIZEENUM.pack(len(sizes), V4L2_PIX_FMT_MJPEG, *[0] * 9)
            )
            fcntl.ioctl(fd, VIDIOC_ENUM_FRAMESIZES, query)
            _, _, kind, width, height = FRMSIZEENUM.unpack(query)[:5]
            if kind != V4L2_FRMSIZE_TYPE_DISCRETE:
                return []
            sizes.append((width, height))
    except OSError:
        return sizes
    finally:
        os.close(fd)

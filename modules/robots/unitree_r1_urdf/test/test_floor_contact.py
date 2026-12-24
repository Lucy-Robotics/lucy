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

import math
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from test_xacro_smoke import _r1_paths
from xacro_helper import run_xacro

IDENTITY = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _transform(element):
    origin = element.find("origin") if element is not None else None
    if origin is None:
        return IDENTITY
    r, p, y = map(float, origin.get("rpy", "0 0 0").split())
    x, yy, z = map(float, origin.get("xyz", "0 0 0").split())
    cr, sr, cp, sp, cy, sy = (math.cos(r), math.sin(r), math.cos(p),
                              math.sin(p), math.cos(y), math.sin(y))
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr, x],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr, yy],
        [-sp, cp * sr, cp * cr, z],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _stl_vertices(path):
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    if 84 + 50 * count == len(data):
        for i in range(count):
            floats = struct.unpack_from("<12f", data, 84 + 50 * i)
            for v in range(3):
                yield floats[3 + 3 * v:6 + 3 * v]
        return
    for line in data.decode().splitlines():
        if line.strip().startswith("vertex"):
            yield tuple(map(float, line.split()[1:4]))


def _lowest_mesh_z(urdf_xml):
    root = ET.fromstring(urdf_xml)
    parent_joint = {j.find("child").get("link"): j for j in root.findall("joint")}

    def world(link):
        t = IDENTITY
        while link in parent_joint:
            joint = parent_joint[link]
            t = _matmul(_transform(joint), t)
            link = joint.find("parent").get("link")
        return t

    lowest = float("inf")
    for link in root.findall("link"):
        for geom in link.findall("collision") + link.findall("visual"):
            mesh = geom.find("geometry/mesh")
            if mesh is None:
                continue
            assert mesh.get("filename").startswith("file://"), mesh.get("filename")
            stl = Path(mesh.get("filename")[7:])
            if not stl.is_file():
                pytest.skip(f"{stl.name}: the original meshes are not in the repo")
            t = _matmul(world(link.get("name")), _transform(geom))
            for x, y, z in _stl_vertices(stl):
                lowest = min(lowest, t[2][0] * x + t[2][1] * y + t[2][2] * z + t[2][3])
    return lowest


def test_feet_rest_on_the_floor_in_the_zero_pose():
    urdf, base = _r1_paths()
    r = run_xacro(
        [
            str(urdf),
            f"base_path:={base}",
            "use_gazebo_sim:=false",
            "use_mock_hardware:=true",
        ]
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert 0.0 <= _lowest_mesh_z(r.stdout) <= 0.005

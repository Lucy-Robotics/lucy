# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.collada import read_collada
import numpy as np
import pytest

DAE = """
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema">
  <asset><unit meter="0.001"/></asset>
  <library_geometries><geometry id="part"><mesh>
    <source id="points"><float_array>0 0 0 10 0 0 0 10 0</float_array></source>
    <vertices id="corners"><input semantic="POSITION" source="#points"/></vertices>
    <{shape} count="1">
      <input semantic="VERTEX" source="#corners" offset="0"/>
      <input semantic="NORMAL" source="#none" offset="1"/>
      <p>0 7 1 7 2 7</p>
    </{shape}>
  </mesh></geometry></library_geometries>
  <library_visual_scenes><visual_scene>
    <node><matrix>1 0 0 5 0 1 0 0 0 0 1 0 0 0 0 1</matrix>
      <node><matrix>0 -1 0 0 1 0 0 0 0 0 1 0 0 0 0 1</matrix>
        <instance_geometry url="#part"/></node></node>
  </visual_scene></library_visual_scenes>
</COLLADA>
"""


def test_a_part_is_placed_by_its_nodes_and_given_in_meters(tmp_path):
    file = tmp_path / "part.dae"
    file.write_text(DAE.format(shape="triangles"), encoding="utf-8")
    points, faces = read_collada(file)
    corners = [[0.005, 0, 0], [0.005, 0.01, 0], [-0.005, 0, 0]]
    np.testing.assert_allclose(points[faces[0]], corners)


def test_a_shape_that_is_not_read_names_its_file(tmp_path):
    file = tmp_path / "part.dae"
    file.write_text(DAE.format(shape="polylist"), encoding="utf-8")
    with pytest.raises(ValueError, match="part.dae: <polylist> is not read"):
        read_collada(file)


@pytest.mark.parametrize("indices", ["", "<p/>"], ids=["no indices", "empty indices"])
def test_a_shape_without_triangles_leaves_the_rest_of_its_part(tmp_path, indices):
    whole = DAE.format(shape="triangles")
    empty = f"""<triangles count="0">
      <input semantic="VERTEX" source="#corners" offset="0"/>{indices}
    </triangles>"""
    file = tmp_path / "part.dae"
    file.write_text(whole.replace("</mesh>", f"{empty}</mesh>"), encoding="utf-8")
    assert len(read_collada(file)[1]) == 1

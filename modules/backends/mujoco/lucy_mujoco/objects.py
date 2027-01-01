# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import xml.etree.ElementTree as ET

import mujoco

FIRM_CONTACT_IMPEDANCE = 0.995
SHORTEST_CONTACT_TIME_STEPS = 2
RED = (0.8, 0.1, 0.1, 1)


def add_objects(spec: mujoco.MjSpec, urdf_xml: str) -> None:
    for tag in ET.fromstring(urdf_xml).iterfind("lucy_object"):
        body = spec.worldbody.add_body(
            name=tag.attrib["name"], pos=_numbers(tag, "xyz")
        )
        body.add_freejoint()
        box = body.add_geom(
            type=mujoco.mjtGeom.mjGEOM_BOX,
            size=[side / 2 for side in _numbers(tag, "size")],
            mass=float(tag.attrib["mass"]),
            rgba=RED,
            priority=1,
        )
        box.solref[0] = SHORTEST_CONTACT_TIME_STEPS * spec.option.timestep
        box.solimp[:2] = FIRM_CONTACT_IMPEDANCE


def _numbers(tag: ET.Element, attribute: str) -> list[float]:
    return [float(number) for number in tag.attrib[attribute].split()]

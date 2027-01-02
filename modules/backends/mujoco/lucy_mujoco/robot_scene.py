# Copyright 2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import xml.etree.ElementTree as ET

import mujoco

PREFIX = "scene/"


def add_robot_scene(spec: mujoco.MjSpec, urdf_xml: str) -> None:
    """
    Put the robot in the scene its package declares, such as a stand it hangs from.

    A body of the scene named as a link gives that link its joints and its sites.
    """
    tag = ET.fromstring(urdf_xml).find("lucy_scene")
    if tag is None:
        return
    scene = mujoco.MjSpec.from_file(tag.attrib["file"])
    straps = [_strap(tendon) for tendon in scene.tendons]
    for body in list(scene.worldbody.bodies):
        link = spec.body(body.name)
        if link is not None:
            _complete_link(link, body)
            scene.delete(body)
    for body in scene.worldbody.bodies:
        spec.worldbody.add_frame().attach_body(body, PREFIX, "")
    for fields, sites in straps:
        tendon = spec.add_tendon(**fields)
        for site in sites:
            tendon.wrap_site(site if spec.site(site) else PREFIX + site)


def _strap(tendon: mujoco.MjsTendon) -> tuple[dict, list[str]]:
    names = ("name", "limited", "range", "width", "rgba")
    fields = {name: getattr(tendon, name) for name in names}
    return fields, [point.target.name for point in tendon.path]


def _complete_link(link: mujoco.MjsBody, body: mujoco.MjsBody) -> None:
    for joint in body.joints:
        link.pos = body.pos
        link.add_joint(type=joint.type, damping=joint.damping)
    for site in body.sites:
        link.add_site(name=site.name, pos=site.pos, size=site.size, rgba=site.rgba)

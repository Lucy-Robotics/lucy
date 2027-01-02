# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import time

from geometry_msgs.msg import Point
from geometry_msgs.msg import Pose
from geometry_msgs.msg import Quaternion
from geometry_msgs.msg import Vector3
from lucy_mujoco.simulation import Simulation
import mujoco
import rclpy
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import ColorRGBA
from visualization_msgs.msg import Marker
from visualization_msgs.msg import MarkerArray

PERIOD_S = 1 / 30
STEADY_DECIMALS = 4


def object_markers(simulation: Simulation) -> list[Marker]:
    model, data = simulation.model, simulation.data
    markers = []
    for body in model.jnt_bodyid[model.jnt_type == mujoco.mjtJoint.mjJNT_FREE]:
        box = model.geom(model.body_geomadr[body])
        x, y, z = data.xpos[body].round(STEADY_DECIMALS).tolist()
        qw, qx, qy, qz = data.xquat[body].round(STEADY_DECIMALS).tolist()
        marker = Marker(type=Marker.CUBE, id=int(body), ns=model.body(body).name)
        marker.header.frame_id = model.body(1).name
        marker.pose = Pose(
            position=Point(x=x, y=y, z=z),
            orientation=Quaternion(x=qx, y=qy, z=qz, w=qw),
        )
        marker.scale = Vector3(**dict(zip("xyz", (2 * box.size).tolist())))
        marker.color = ColorRGBA(**dict(zip("rgba", box.rgba.tolist())))
        drawn = model.geom(model.body_geomadr[body] + model.body_geomnum[body] - 1)
        if drawn.type == mujoco.mjtGeom.mjGEOM_MESH:
            marker.type = Marker.MESH_RESOURCE
            name = model.mesh(drawn.dataid[0]).name
            marker.mesh_resource = name.removeprefix(f"{marker.ns} ")
        markers.append(marker)
    return markers


def object_publisher(simulation: Simulation) -> Callable[[], None]:
    if not object_markers(simulation):
        return lambda: None
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("lucy_mujoco")
    publisher = node.create_publisher(MarkerArray, "/lucy/scene_objects", 1)
    next_time = 0.0

    def publish() -> None:
        nonlocal next_time
        now = time.monotonic()
        if now >= next_time:
            next_time = now + PERIOD_S
            publisher.publish(MarkerArray(markers=object_markers(simulation)))

    return publish

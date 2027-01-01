# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.simulation import Simulation
import numpy as np


def grab(simulation: Simulation, joint: int) -> None:
    model, data = simulation.model, simulation.data
    body = model.jnt_bodyid[joint]
    first = model.body_geomadr[body]
    from_axis = np.cross(
        data.geom_xpos[first : first + model.body_geomnum[body]] - data.xanchor[joint],
        data.xaxis[joint],
    )
    farthest = first + np.linalg.norm(from_axis, axis=1).argmax()
    rotation = data.xmat[body].reshape(3, 3)
    simulation.mouse.select = body
    simulation.mouse.localpos = rotation.T @ (data.geom_xpos[farthest] - data.xpos[body])


def drag_to(simulation: Simulation, joint: int, angle: float) -> None:
    model, data, mouse = simulation.model, simulation.data, simulation.mouse
    rotation = data.xmat[mouse.select].reshape(3, 3)
    axis, center = data.xaxis[joint], data.xanchor[joint]
    arm = data.xpos[mouse.select] + rotation @ mouse.localpos - center
    turn = angle - data.qpos[model.jnt_qposadr[joint]]
    mouse.active = 1
    mouse.refselpos = (
        center
        + arm * np.cos(turn)
        + np.cross(axis, arm) * np.sin(turn)
        + axis * (axis @ arm) * (1 - np.cos(turn))
    )

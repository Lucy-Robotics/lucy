/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { URDFRobot } from 'urdf-loader';
import { wrapAngle } from './robotModel.utils';

const ANGLE_SMOOTHING_RATE = 12;
const ANGLE_SNAP_EPSILON = 1e-4;

/** Glides the displayed angles towards the targets and returns the ones that moved. */
export function smoothJointAngles(
    displayed: Map<string, number>,
    targets: Iterable<[string, number]>,
    robot: URDFRobot,
    delta: number,
): Record<string, number> {
    const alpha = 1 - Math.exp(-delta * ANGLE_SMOOTHING_RATE);
    const moved: Record<string, number> = {};
    for (const [name, target] of targets) {
        const prev = displayed.get(name);
        let next = target;
        if (prev !== undefined) {
            // Continuous joints take the short way around a ±π wrap
            const diff = robot.joints[name]?.jointType === 'continuous' ? wrapAngle(target - prev) : target - prev;
            if (Math.abs(diff) > ANGLE_SNAP_EPSILON) next = prev + diff * alpha;
        }
        if (next !== prev) {
            displayed.set(name, next);
            moved[name] = next;
        }
    }
    return moved;
}

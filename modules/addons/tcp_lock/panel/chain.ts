/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Euler, Matrix4, Quaternion, Vector3 } from 'three';
import type { JointPositions } from '@panel/Utils/jointStateMessage.ts';

export interface ChainJoint {
    name: string;
    type: 'fixed' | 'rotating' | 'sliding';
    origin: Matrix4;
    axis: Vector3;
}

/** The joints from the root link of a robot to one of its links. */
export type Chain = ChainJoint[];

const TYPES: Record<string, ChainJoint['type']> = { fixed: 'fixed', revolute: 'rotating', continuous: 'rotating', prismatic: 'sliding' };

const childNamed = (node: Element, name: string) => Array.from(node.children).find(({ nodeName }) => nodeName === name);
const numbers = (text: string | null | undefined, fallback: number[]) => text?.trim().split(/\s+/).map(Number) ?? fallback;

function originOf(joint: Element): Matrix4 {
    const origin = childNamed(joint, 'origin');
    const [x, y, z] = numbers(origin?.getAttribute('xyz'), [0, 0, 0]);
    const [roll, pitch, yaw] = numbers(origin?.getAttribute('rpy'), [0, 0, 0]);
    return new Matrix4().makeRotationFromEuler(new Euler(roll, pitch, yaw, 'ZYX')).setPosition(x, y, z);
}

/** Null when `link` is not in the robot, or when a joint on the way does not move on its own. */
export function chainTo(robotNode: Element, link: string): Chain | null {
    const byChild = new Map(Array.from(robotNode.children)
        .filter(({ nodeName }) => nodeName === 'joint')
        .map((joint) => [childNamed(joint, 'child')?.getAttribute('link'), joint]));
    const chain: Chain = [];
    for (let joint = byChild.get(link); joint; joint = byChild.get(childNamed(joint, 'parent')?.getAttribute('link'))) {
        const type = TYPES[joint.getAttribute('type') ?? ''];
        if (!type || childNamed(joint, 'mimic') || chain.length > byChild.size) return null;
        chain.unshift({
            name: joint.getAttribute('name') ?? '',
            type,
            origin: originOf(joint),
            axis: new Vector3(...numbers(childNamed(joint, 'axis')?.getAttribute('xyz'), [1, 0, 0])).normalize(),
        });
    }
    return chain.length > 0 ? chain : null;
}

/** Where the end of the chain is, in the root frame. */
export function endOf(chain: Chain, pose: JointPositions): Vector3 {
    const frame = new Matrix4();
    for (const { name, type, origin, axis } of chain) {
        frame.multiply(origin);
        if (type === 'fixed') continue;
        const value = pose[name] ?? 0;
        frame.multiply(type === 'rotating'
            ? new Matrix4().makeRotationFromQuaternion(new Quaternion().setFromAxisAngle(axis, value))
            : new Matrix4().makeTranslation(axis.clone().multiplyScalar(value)));
    }
    return new Vector3().setFromMatrixPosition(frame);
}

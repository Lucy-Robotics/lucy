/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type ROSLIB from 'roslib';
import type { JointPositions } from '../../../Utils/jointStateMessage.ts';
import { RosService } from '../ros.service.ts';
import { tapRosJson } from '../tapRosJson.ts';
import { callRosService } from '../callRosService.ts';

const ACTION = '/lucy/move_joints';
const ACTION_TYPE = 'lucy_msgs/action/MoveJoints';
const SUCCEEDED = 4;
const PLAN_SERVICE = '/lucy/plan_move';
const PLAN_TYPE = 'lucy_msgs/srv/PlanMove';
const PLAN_TIMEOUT_MS = 2000;

export interface MoveGoal {
    name: string;
    value: number;
    heldLink: string;
}

export interface MoveListener {
    onPose: (pose: JointPositions) => void;
    onBlocked: (joint: string) => void;
    /** With why, when the move did not run to its end. */
    onEnd: (failure?: string) => void;
}

type Bridge = ROSLIB.Ros & { callOnConnection: (message: Record<string, unknown>) => void };

interface Feedback {
    joint_names: string[];
    positions: number[];
    blocked_joint: string;
}

let sent = 0;

const requestOf = ({ name, value, heldLink }: MoveGoal) => ({ joint_names: [name], positions: [value], held_link: heldLink });
const poseOf = (names: string[], positions: number[]): JointPositions => Object.fromEntries(names.map((name, i) => [name, positions[i]]));

/** Where a move would end, without moving anything. Null when the planner cannot tell. */
export async function requestPlan(goal: MoveGoal): Promise<JointPositions | null> {
    try {
        const plan = await callRosService<{ success: boolean; joint_names: string[]; positions: number[] }>(
            PLAN_SERVICE, PLAN_TYPE, requestOf(goal), { timeoutMs: PLAN_TIMEOUT_MS });
        return plan.success ? poseOf(plan.joint_names, plan.positions) : null;
    } catch {
        return null;
    }
}

function failureOf(msg: Record<string, unknown>): string | undefined {
    if (typeof msg.values === 'string') return msg.values;
    return msg.status === SUCCEEDED ? undefined : (msg.values as { message: string }).message;
}

/** Asks the planner to move one joint. Returns how to cancel the move. */
export function sendMoveGoal(goal: MoveGoal, listener: MoveListener): () => void {
    const ros = RosService.getInstance().rosConnection as Bridge | null;
    if (!ros) {
        listener.onEnd('ROS bridge is not connected');
        return () => {};
    }
    const id = `move-joints-${Date.now()}-${++sent}`;
    const untap = tapRosJson(ros, (msg) => {
        if (msg.id !== id) return;
        if (msg.op === 'action_feedback') {
            const { joint_names, positions, blocked_joint } = msg.values as Feedback;
            if (blocked_joint) listener.onBlocked(blocked_joint);
            listener.onPose(poseOf(joint_names, positions));
        } else if (msg.op === 'action_result') {
            untap();
            listener.onEnd(failureOf(msg));
        }
    });
    ros.callOnConnection({
        op: 'send_action_goal',
        id,
        action: ACTION,
        action_type: ACTION_TYPE,
        feedback: true,
        args: { ...requestOf(goal), max_velocity: 0 },
    });
    return () => ros.callOnConnection({ op: 'cancel_action_goal', id, action: ACTION });
}

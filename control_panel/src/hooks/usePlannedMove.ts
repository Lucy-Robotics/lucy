/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef } from 'react';
import { message } from 'antd';
import type { JointConstraint } from '../features/jointConstraint.ts';
import { sendMoveGoal } from '../Services/ros/handlers/MoveJoints.handler.ts';
import type { JointPositions } from '../Utils/jointStateMessage.ts';

interface PlannedMoveOptions {
    constraint: JointConstraint | undefined;
    isSending: boolean;
    /** Shows where the planner asks the joints to be: nothing is published. */
    followPose: (pose: JointPositions) => void;
    /** While true, the planner alone commands the joints. */
    onPlanning: (planning: boolean) => void;
}

/** Hands the moves made under a constraint to the planner, and cancels them when the constraint or our control ends. */
export function usePlannedMove({ constraint, isSending, followPose, onPlanning }: PlannedMoveOptions) {
    const current = useRef<{ cancel: () => void; cancelled: boolean } | null>(null);

    const end = useCallback(() => {
        if (!current.current) return;
        current.current = null;
        onPlanning(false);
    }, [onPlanning]);

    const cancel = useCallback(() => {
        const move = current.current;
        if (!move || move.cancelled) return;
        move.cancelled = true;
        move.cancel();
    }, []);

    useEffect(() => cancel, [cancel, constraint]);

    useEffect(() => {
        if (isSending) return;
        cancel();
        end();
    }, [isSending, cancel, end]);

    return useCallback((name: string, value: number) => {
        if (!constraint) return;
        const move = { cancel: () => {}, cancelled: false };
        const isLatest = () => current.current === move;
        let warned = false;
        current.current = move;
        onPlanning(true);
        move.cancel = sendMoveGoal({ name, value, heldLink: constraint.heldLinkFor(name) }, {
            onPose: (pose) => { if (isLatest()) followPose(pose); },
            onBlocked: (joint) => {
                if (!isLatest() || warned) return;
                warned = true;
                message.warning({ content: constraint.blockedMessage(joint), key: 'joint-constraint' });
            },
            onEnd: (failure) => {
                if (!isLatest()) return;
                if (failure && !warned && !move.cancelled) message.warning({ content: failure, key: 'joint-constraint' });
                end();
            },
        });
    }, [constraint, followPose, onPlanning, end]);
}

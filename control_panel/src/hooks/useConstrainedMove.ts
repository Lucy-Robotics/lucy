/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef } from 'react';
import type { JointConstraint } from '../features/jointConstraint.ts';
import type { JointPositions } from '../Utils/jointStateMessage.ts';

interface ConstrainedMoveOptions {
    constraint: JointConstraint | undefined;
    isSending: boolean;
    /** Shows where the move asks the joints to be: nothing is published. */
    followPose: (pose: JointPositions) => void;
    /** While true, the constraint alone commands the joints. */
    onMoving: (moving: boolean) => void;
    warn: (text: string) => void;
}

/** Hands the moves made under a constraint to it, and cancels them when the constraint or our control ends. */
export function useConstrainedMove({ constraint, isSending, followPose, onMoving, warn }: ConstrainedMoveOptions) {
    const current = useRef<{ cancel: () => void; cancelled: boolean } | null>(null);

    const end = useCallback(() => {
        if (!current.current) return;
        current.current = null;
        onMoving(false);
    }, [onMoving]);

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
        onMoving(true);
        move.cancel = constraint.move(name, value, {
            onPose: (pose) => { if (isLatest()) followPose(pose); },
            onBlocked: (joint) => {
                if (!isLatest() || warned) return;
                warned = true;
                warn(constraint.blockedMessage(joint));
            },
            onEnd: (failure) => {
                if (!isLatest()) return;
                if (failure && !warned && !move.cancelled) warn(failure);
                end();
            },
        });
    }, [constraint, followPose, onMoving, end, warn]);
}

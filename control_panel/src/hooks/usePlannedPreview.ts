/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { JointConstraint } from '../features/jointConstraint.ts';
import { requestPlan, type MoveGoal } from '../Services/ros/handlers/MoveJoints.handler.ts';
import type { JointPositions } from '../Utils/jointStateMessage.ts';
import { useJointMove, type JointMoveStore } from './useJointMove.ts';

interface PlannedPreviewOptions {
    store: JointMoveStore;
    constraint: JointConstraint | undefined;
    isSending: boolean;
}

/**
 * Where the planner would end a move made under a constraint. `preview` is undefined without a constraint,
 * null until the planner answers; `ask` is for a move that ends without the slider being held.
 */
export function usePlannedPreview({ store, constraint, isSending }: PlannedPreviewOptions) {
    const held = useJointMove(store);
    const [planned, setPlanned] = useState<JointPositions | null>(null);
    const wanted = useRef<MoveGoal | null>(null);
    const asking = useRef(false);
    const epoch = useRef(0);
    const sent = useRef(false);

    const discard = useCallback(() => {
        epoch.current++;
        wanted.current = null;
        setPlanned(null);
    }, []);

    /** One request at a time: whatever was asked meanwhile, only the latest is sent next. */
    const flush = useCallback(async () => {
        if (asking.current) return;
        asking.current = true;
        while (wanted.current) {
            const goal = wanted.current;
            const asked = epoch.current;
            wanted.current = null;
            const pose = await requestPlan(goal);
            if (asked === epoch.current) setPlanned(pose);
        }
        asking.current = false;
    }, []);

    const request = useCallback((name: string, value: number) => {
        if (!constraint || !isSending) return;
        wanted.current = { name, value, heldLink: constraint.heldLinkFor(name) };
        void flush();
    }, [constraint, isSending, flush]);

    useEffect(() => discard, [discard, constraint, isSending]);

    useEffect(() => {
        if (held) {
            sent.current = false;
            request(held.name, held.value);
        } else if (!sent.current) {
            discard();
        }
    }, [held, request, discard]);

    const ask = useCallback((name: string, value: number) => {
        sent.current = true;
        request(name, value);
    }, [request]);

    return { preview: constraint ? planned : undefined, ask };
}

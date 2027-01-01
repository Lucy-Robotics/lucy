/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { JointConstraint } from '../features/jointConstraint.ts';
import type { JointPositions } from '../Utils/jointStateMessage.ts';
import { useJointMove, type JointMoveStore } from './useJointMove.ts';

interface ConstrainedPreviewOptions {
    store: JointMoveStore;
    constraint: JointConstraint | undefined;
    isSending: boolean;
}

/**
 * Where a move made under a constraint would end. `preview` is undefined without a constraint,
 * null until the constraint answers; `ask` is for a move that ends without the slider being held.
 */
export function useConstrainedPreview({ store, constraint, isSending }: ConstrainedPreviewOptions) {
    const held = useJointMove(store);
    const [planned, setPlanned] = useState<JointPositions | null>(null);
    const wanted = useRef<(() => Promise<JointPositions | null>) | null>(null);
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
            const preview = wanted.current;
            const asked = epoch.current;
            wanted.current = null;
            const pose = await preview();
            if (asked === epoch.current) setPlanned(pose);
        }
        asking.current = false;
    }, []);

    const request = useCallback((name: string, value: number) => {
        if (!constraint || !isSending) return;
        wanted.current = () => constraint.preview(name, value);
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

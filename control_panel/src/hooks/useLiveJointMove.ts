/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import type { JointMove, JointMoveStore } from './useJointMove';

export const LIVE_STEP_MS = 50;

export function useLiveJointMove(
    store: JointMoveStore,
    isLive: boolean,
    send: (name: string, value: number) => void,
): void {
    useEffect(() => {
        if (!isLive) return;
        let startedBefore = store.get() !== null;
        let sent: JointMove | null = null;
        let timer: number | undefined;

        const sendLatest = () => {
            timer = undefined;
            const move = store.get();
            if (!move || (move.name === sent?.name && move.value === sent.value)) return;
            sent = move;
            send(move.name, move.value);
            timer = window.setTimeout(sendLatest, LIVE_STEP_MS);
        };

        const unsubscribe = store.subscribe(() => {
            if (store.get() === null) {
                startedBefore = false;
                sent = null;
            } else if (!startedBefore && timer === undefined) {
                sendLatest();
            }
        });

        return () => {
            unsubscribe();
            window.clearTimeout(timer);
        };
    }, [store, isLive, send]);
}

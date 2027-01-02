/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import { copyText } from '../Utils/copyText';

export type CopyState = 'idle' | 'copied' | 'failed';

export const COPY_FEEDBACK_MS = 2000;

export function useCopy(): { state: CopyState; copy: (text: string) => Promise<void> } {
    const [state, setState] = useState<CopyState>('idle');
    const reset = useRef<ReturnType<typeof setTimeout>>(undefined);
    const latest = useRef(0);
    useEffect(() => () => {
        latest.current++;
        clearTimeout(reset.current);
    }, []);

    const copy = async (text: string) => {
        const attempt = ++latest.current;
        const copied = await copyText(text);
        if (attempt !== latest.current) return;
        clearTimeout(reset.current);
        setState(copied ? 'copied' : 'failed');
        reset.current = setTimeout(() => setState('idle'), COPY_FEEDBACK_MS);
    };
    return { state, copy };
}

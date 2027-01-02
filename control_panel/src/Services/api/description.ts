/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RobotStream } from './robotStream.ts';

/** Without it, a request the API never answers would leave the view empty for good. */
const ANSWER_TIMEOUT_MS = 5000;

export async function fetchRobotDescription(): Promise<string | null> {
    const stream = RobotStream.getInstance();
    if (!stream.isOpen) return null;
    try {
        const response = await fetch(`${stream.basePath}/robot/description`, { cache: 'no-store', signal: AbortSignal.timeout(ANSWER_TIMEOUT_MS) });
        return response.ok ? await response.text() : null;
    } catch {
        return null;
    }
}

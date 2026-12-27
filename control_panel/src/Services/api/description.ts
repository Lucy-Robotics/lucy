/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RobotStream } from './robotStream.ts';

export async function fetchRobotDescription(): Promise<string | null> {
    const stream = RobotStream.getInstance();
    if (!stream.isOpen) return null;
    try {
        const response = await fetch(`${stream.basePath}/robot/description`, { cache: 'no-store' });
        return response.ok ? await response.text() : null;
    } catch {
        return null;
    }
}

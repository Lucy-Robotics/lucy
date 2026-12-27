/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { InstanceStack } from '../Services/lucyd/instances.ts';
import type { StackStatus } from './stackStatus.ts';

export function lucydStackStatus(robot: string, stack: InstanceStack, failure: string | null): StackStatus {
    if (failure !== null) return { robot, ready: false, status: 'crashed', label: failure };
    if (stack.ready) return { robot, ready: true, status: 'running', label: 'Running' };
    return { robot, ready: false, status: 'loading', label: '' };
}

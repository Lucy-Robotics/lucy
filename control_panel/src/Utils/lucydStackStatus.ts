/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { InstanceStack, InstanceUnit } from '../Services/lucyd/instances.ts';
import { STAGES_BEFORE_BRIDGE } from './stackStatus.ts';
import type { StackStatus } from './stackStatus.ts';

const isUp = (unit: InstanceUnit): boolean => unit.state === 'active' && !unit.job;
const isInvolved = (unit: InstanceUnit): boolean => unit.state !== 'inactive' || unit.job !== undefined;
const nameWithoutInstance = (unit: InstanceUnit): string => unit.name.split('@')[0];

export function lucydStackStatus(robot: string, stack: InstanceStack, failure: string | null): StackStatus {
    const base = { robot, ready: false, index: 0, total: 0 };
    if (failure !== null) return { ...base, status: 'crashed', label: failure };
    if (stack.ready) return { ...base, status: 'running', ready: true, label: 'Running' };

    const units = stack.units.filter(isInvolved);
    if (units.length === 0) return { ...base, status: 'loading', label: 'Waiting for lucyd' };
    const up = units.filter(isUp);
    const names = [...up, ...units.filter((unit) => !isUp(unit))].map(nameWithoutInstance);
    const current = Math.min(up.length, names.length - 1);
    return {
        ...base,
        status: 'loading',
        index: STAGES_BEFORE_BRIDGE + current + 1,
        total: STAGES_BEFORE_BRIDGE + names.length,
        label: names[current],
        stages: [...Array<string>(STAGES_BEFORE_BRIDGE).fill(''), ...names],
    };
}

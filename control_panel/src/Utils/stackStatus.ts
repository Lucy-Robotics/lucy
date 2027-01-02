/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const STACK_STATES = ['loading', 'running', 'stopping', 'stopped', 'crashed'] as const;

export type StackState = (typeof STACK_STATES)[number];

export interface StackStatus {
    robot: string;
    status: StackState;
    ready: boolean;
    label: string;
    backend?: string;
    backends?: string[];
}

export function parseStackStatus(json: unknown): StackStatus | null {
    if (typeof json !== 'string') return null;
    try {
        const { robot, status, ready, label, backend, backends } = JSON.parse(json);
        const isValid = typeof robot === 'string'
            && STACK_STATES.includes(status)
            && typeof ready === 'boolean'
            && typeof label === 'string';
        if (!isValid) return null;
        const hasBackends = typeof backend === 'string' && Array.isArray(backends) && backends.every((id) => typeof id === 'string');
        return { robot, status, ready, label, ...(hasBackends ? { backend, backends } : {}) };
    } catch {
        return null;
    }
}

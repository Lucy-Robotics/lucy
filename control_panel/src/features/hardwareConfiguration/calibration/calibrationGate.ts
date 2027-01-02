/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CalibrationPhase, CalibrationStatus, HardwareIdentity, HealthCheck } from './calibrationModel.ts';

/** Phases where the arm's health decides whether the wizard may move on. */
const GATED_PHASES: ReadonlySet<CalibrationPhase> = new Set(['idle', 'mid_pose', 'joints', 'review']);

/** The required checks failing now. Starting takes the control lock, so it is not asked for before. */
export function blockingChecks(phase: CalibrationPhase, health: HealthCheck[]): HealthCheck[] {
    if (!GATED_PHASES.has(phase)) return [];
    return health.filter((c) => c.required && !c.ok && !(phase === 'idle' && c.id === 'control_lock'));
}

/** True while the wizard must not act: a required check fails, or none has been reported yet. */
export function calibrationBlocked(phase: CalibrationPhase, health: HealthCheck[]): boolean {
    if (!GATED_PHASES.has(phase)) return false;
    return health.length === 0 || blockingChecks(phase, health).length > 0;
}

const PORT_LOST_STATES: ReadonlySet<string> = new Set(['no_adapter', 'selected_missing', 'open_failed', 'unreachable']);

export function portLost(identity: HardwareIdentity | null): boolean {
    return identity !== null && PORT_LOST_STATES.has(identity.state);
}

export function armUnreachable(identity: HardwareIdentity | null): boolean {
    return portLost(identity) || identity?.state === 'bus_dead';
}

export function followerMissing(status: Pick<CalibrationStatus, 'phase' | 'arms'>): boolean {
    return status.phase !== 'unsupported' && !status.arms.some((plugged) => plugged.open);
}

export function controlUnavailableReason(blockedReason: string, identity: HardwareIdentity | null): string {
    if (blockedReason) return blockedReason;
    if (identity && !identity.control_allowed && identity.state !== 'unsupported') return identity.message || identity.state;
    return '';
}

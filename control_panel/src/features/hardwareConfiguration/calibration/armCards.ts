/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CalibrationJoint, PluggedArm } from './calibrationModel.ts';

export const MOVED_TICKS = 40;

export type ArmTone = 'ok' | 'todo' | 'idle';

export interface ArmDescription {
    title: string;
    note: string;
    tone: ArmTone;
}

export function describeArm(arm: PluggedArm): ArmDescription {
    if (!arm.open) {
        return arm.state === 'known'
            ? { title: 'Another follower', note: `Calibrated as ${arm.preset}, not in use now.`, tone: 'idle' }
            : {
                title: 'Leader arm, or a new arm',
                note: 'Lucy does not know this arm. The leader needs no calibration in Lucy.',
                tone: 'idle',
            };
    }
    switch (arm.state) {
        case 'match':
            return { title: 'Follower', note: 'Calibrated: nothing to do.', tone: 'ok' };
        case 'offsets_differ':
            return {
                title: 'Follower: calibrate again',
                note: 'It was recalibrated outside Lucy (LeRobot, LeLab), so Lucy no longer trusts its limits and won\'t drive it until it is calibrated here again.',
                tone: 'todo',
            };
        case 'no_binding':
            return { title: 'Follower: needs calibration', note: 'Not calibrated in Lucy yet, so Lucy won\'t drive it.', tone: 'todo' };
        default:
            return { title: 'Follower', note: 'Checking this arm…', tone: 'idle' };
    }
}

export function armMoved(previous: CalibrationJoint[], current: CalibrationJoint[]): boolean {
    return current.some((joint) => {
        const before = previous.find((j) => j.name === joint.name)?.ticks;
        return before != null && joint.ticks != null && Math.abs(joint.ticks - before) >= MOVED_TICKS;
    });
}

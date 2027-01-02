/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CalibrationJoint, PluggedArm } from './calibrationModel.ts';

export const MOVED_TICKS = 40;

export type ArmTone = 'ok' | 'todo' | 'idle';

export type ArmRole = 'follower' | 'leader';

export function portChoices(arms: PluggedArm[], role: ArmRole): PluggedArm[] {
    const other: ArmRole = role === 'leader' ? 'follower' : 'leader';
    return arms.filter((arm) => arm.role !== other);
}

export interface ArmDescription {
    title: string;
    note: string;
    tone: ArmTone;
}

export function describeArm(arm: PluggedArm): ArmDescription {
    if (arm.role === 'leader') return { title: 'Leader arm', note: 'Drives the follower in teleoperation.', tone: 'idle' };
    if (!arm.open) {
        return arm.state === 'known'
            ? { title: 'Another follower', note: `Calibrated as ${arm.preset}, not in use now.`, tone: 'idle' }
            : { title: 'A new arm', note: 'Choose it as the follower or the leader above.', tone: 'idle' };
    }
    switch (arm.state) {
        case 'match':
            return { title: 'Follower', note: 'Calibrated: nothing to do.', tone: 'ok' };
        case 'offsets_differ':
            return {
                title: 'Follower: calibration found on the arm',
                note: 'It carries a calibration from outside this Lucy (LeRobot, LeLab, another computer): apply it from the banner, or calibrate here.',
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

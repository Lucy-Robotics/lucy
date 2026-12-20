/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import Icon from '@ant-design/icons';

export const NOT_RUNNING_HINT = 'The leader node is not running: start Core';

export interface LeaderStatus {
    enabled: boolean;
    device: string;
    serial?: string;
    calibrated: boolean | null;
    reading: boolean;
    /** A leader arm is plugged in, found while the node was off. */
    available?: boolean;
    problem: boolean;
    message: string;
}

const LeaderArmSvg = () => (
    <svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor"
        strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M4 21h8" />
        <path d="M8 21v-5l4-7 6 2" />
        <circle cx="12" cy="9" r="1.5" />
        <path d="M18 11l2-3M18 11l2 2" />
    </svg>
);

export function railItem(status: LeaderStatus | null, open: boolean, toggle: () => void) {
    return {
        key: 'leader',
        icon: <Icon component={LeaderArmSvg} />,
        label: `Leader arm: ${status?.problem ? status.message : 'connection, calibration and follow'}`,
        caption: 'LEADER',
        onClick: toggle,
        active: open && !status?.problem,
        danger: !!status?.problem,
        disabled: status === null,
        disabledReason: NOT_RUNNING_HINT,
    };
}

export function followBlocker(status: LeaderStatus | null, isSending: boolean): string | null {
    if (!status?.reading) return 'Connect a calibrated leader arm first';
    if (!isSending) return 'Take control to follow';
    return null;
}

export function fastHint(isSending: boolean, switching: boolean): string {
    if (switching) return 'Restarting the control of the arm';
    return isSending
        ? 'Turn Control Robot off to change Fast: it restarts the control of the arm'
        : 'Follows sooner: control at 100 Hz instead of 60, for about twice the processor use';
}

export const LEADER_CALIBRATE_COMMAND = 'lerobot-calibrate --teleop.type=so101_leader --teleop.port=<port> --teleop.id=<name>';

export interface LeaderIssue {
    text: string;
    hint?: string;
    action: 'none' | 'copy';
}

export function leaderIssues(status: LeaderStatus | null): LeaderIssue[] {
    const issues: LeaderIssue[] = [];
    if (!status) return [{ text: 'Leader node not running', hint: NOT_RUNNING_HINT, action: 'none' }];
    if (!status.device) issues.push({ text: 'Leader not found', hint: status.message, action: 'none' });
    if (status.calibrated === false) {
        issues.push({ text: 'Calibrate leader', hint: `Click to copy: ${LEADER_CALIBRATE_COMMAND}`, action: 'copy' });
    }
    return issues;
}

export interface PoseStore {
    get(): Record<string, number> | null;
    set(pose: Record<string, number>): void;
    clear(): void;
    subscribe(listener: (pose: Record<string, number>) => void): () => void;
}

export function createPoseStore(): PoseStore {
    let latest: Record<string, number> | null = null;
    const listeners = new Set<(pose: Record<string, number>) => void>();
    return {
        get: () => latest,
        set(pose) {
            latest = pose;
            listeners.forEach((listener) => listener(pose));
        },
        clear() {
            latest = null;
        },
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        },
    };
}

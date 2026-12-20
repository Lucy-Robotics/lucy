/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { lazy, Suspense } from 'react';
import { Button, message, Tooltip } from 'antd';
import { StreamSwitch } from '@panel/Components/StreamSwitch.tsx';
import { UI_TEXT_SECONDARY_MUTED } from '@panel/Constants/uiTheme.ts';
import { fastHint, followBlocker, leaderIssues, LEADER_CALIBRATE_COMMAND, type LeaderIssue, type LeaderStatus, type PoseStore } from './railItem.tsx';

const LeaderView = lazy(() => import('./LeaderView.tsx'));

export interface LeaderHeaderProps {
    status: LeaderStatus | null;
    isSending: boolean;
    fast: boolean;
    switchingFast: boolean;
    onFast: (fast: boolean) => void;
}

const WARNING = 'var(--color-status-warning)';

export function LeaderHeader({ status, isSending, fast, switchingFast, onFast }: LeaderHeaderProps) {
    const issues = leaderIssues(status);
    const blocker = followBlocker(status, isSending);
    const act = (issue: LeaderIssue) => {
        if (issue.action === 'copy') {
            void navigator.clipboard.writeText(LEADER_CALIBRATE_COMMAND).then(() => message.success('Command copied'));
        }
    };
    return (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: 1, whiteSpace: 'nowrap', fontFamily: 'monospace', fontSize: 14 }}>
            {issues.length === 0 && (
                <span style={{ color: blocker ? 'var(--color-text-secondary)' : 'var(--color-status-active)' }}>
                    {blocker ?? 'Following'}
                </span>
            )}
            {issues.map((issue) => (
                <Tooltip key={issue.text} title={issue.hint}>
                    <Button
                        size="small"
                        type="link"
                        style={{ padding: 0, fontFamily: 'inherit', color: WARNING, cursor: issue.action === 'none' ? 'default' : 'pointer' }}
                        onClick={() => act(issue)}
                    >
                        {issue.text}
                    </Button>
                </Tooltip>
            ))}
            <Tooltip title={fastHint(isSending, switchingFast)}>
                <span
                    onMouseDown={(e) => e.stopPropagation()}
                    style={{ display: 'flex', alignItems: 'center', gap: 4, marginLeft: 'auto' }}
                >
                    <span style={{ color: UI_TEXT_SECONDARY_MUTED, fontFamily: 'monospace', fontSize: 10 }}>FAST</span>
                    <StreamSwitch value={fast} onChange={onFast} disabled={isSending || switchingFast} />
                </span>
            </Tooltip>
        </div>
    );
}

export function LeaderBody({ status, store }: { status: LeaderStatus | null; store: PoseStore | null }) {
    if (!status?.reading || !store) {
        return (
            <div style={{
                height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center',
                color: 'var(--color-text-secondary)', fontSize: 12, background: 'var(--color-main)', padding: 12, textAlign: 'center',
            }}>
                {status?.problem ? status.message : null}
            </div>
        );
    }
    return (
        <Suspense fallback={null}>
            <LeaderView store={store} serial={status.serial} device={status.device} />
        </Suspense>
    );
}

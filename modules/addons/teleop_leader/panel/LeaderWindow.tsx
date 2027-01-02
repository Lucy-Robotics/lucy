/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Fragment, lazy, Suspense } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, Tooltip } from 'antd';
import { ROUTES } from '@panel/Constants/routes.ts';
import { followBlocker, leaderIssues, type LeaderStatus, type PoseStore } from './railItem.tsx';

const LeaderView = lazy(() => import('./LeaderView.tsx'));

export interface LeaderHeaderProps {
    status: LeaderStatus | null;
    isSending: boolean;
}

const WARNING = 'var(--color-status-warning)';

export function LeaderHeader({ status, isSending }: LeaderHeaderProps) {
    const navigate = useNavigate();
    const issues = leaderIssues(status);
    const blocker = followBlocker(status, isSending);
    return (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {issues.length === 0 && (
                <span style={{ color: blocker ? 'var(--color-text-secondary)' : 'var(--color-status-active)', fontSize: 12 }}>
                    {blocker ?? 'Following'}
                </span>
            )}
            {issues.map(({ text, hint, calibrate }) => (
                <Fragment key={text}>
                    <Tooltip title={hint}>
                        <span tabIndex={0} style={{ color: WARNING, fontSize: 12, whiteSpace: 'nowrap' }}>{text}</span>
                    </Tooltip>
                    {calibrate && (
                        <Button size="small" onClick={() => navigate(ROUTES.robotConfiguration, { state: { calibrate: 'leader' } })}>
                            Calibrate
                        </Button>
                    )}
                </Fragment>
            ))}
        </div>
    );
}

export function LeaderBody({ status, store }: { status: LeaderStatus | null; store: PoseStore | null }) {
    if (!status?.reading || !store) {
        return <div style={{ height: '100%', background: 'var(--color-main)' }} />;
    }
    return (
        <Suspense fallback={null}>
            <LeaderView store={store} serial={status.serial} device={status.device} />
        </Suspense>
    );
}

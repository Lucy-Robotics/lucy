/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useRef, useSyncExternalStore } from 'react';
import { ControlLossWatch } from '../Services/ros/controlLoss';

const BACKDROP: React.CSSProperties = {
    position: 'fixed',
    inset: 0,
    zIndex: 2000,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 16,
    background: 'color-mix(in srgb, var(--color-status-error) 35%, rgba(0, 0, 0, 0.75))',
};

const BOX: React.CSSProperties = {
    width: 'min(760px, 100%)',
    padding: 'clamp(20px, 5vw, 48px)',
    display: 'flex',
    flexDirection: 'column',
    gap: 20,
    fontFamily: 'monospace',
    fontSize: 16,
    color: 'var(--color-text-primary)',
    background: 'var(--color-main-elevated)',
    border: '6px solid var(--color-status-error)',
    outline: 'none',
};

const BUTTON: React.CSSProperties = {
    padding: '14px 20px',
    background: 'transparent',
    border: '2px solid var(--color-status-error)',
    color: 'var(--color-text-primary)',
    fontFamily: 'monospace',
    fontSize: 16,
    fontWeight: 700,
    cursor: 'pointer',
};

export const ControlLostAlert: React.FC = () => {
    const watch = ControlLossWatch.getInstance();
    const loss = useSyncExternalStore(watch.subscribe, watch.get);
    const boxRef = useRef<HTMLDivElement>(null);

    // Focus the box, not its button: a key already held down must not close it unread.
    useEffect(() => { if (loss) boxRef.current?.focus(); }, [loss]);

    if (!loss) return null;

    return (
        <div style={BACKDROP}>
            <div
                ref={boxRef}
                role="alertdialog"
                aria-modal="true"
                aria-labelledby="control-lost-title"
                aria-describedby="control-lost-reason"
                tabIndex={-1}
                style={BOX}
            >
                <strong id="control-lost-title" style={{ color: 'var(--color-status-error)', fontSize: 'clamp(28px, 7vw, 52px)', lineHeight: 1.1 }}>
                    CONTROL LOST
                </strong>
                <strong id="control-lost-reason" style={{ fontSize: 20 }}>
                    {loss.reason.charAt(0).toUpperCase() + loss.reason.slice(1)}.
                </strong>
                <span>
                    At {new Date(loss.at).toLocaleTimeString()}, this page stopped controlling the robot.
                    Without control the motors let go: the arm may have dropped.
                </span>
                <button type="button" style={BUTTON} onClick={watch.acknowledge}>I UNDERSTAND</button>
            </div>
        </div>
    );
};

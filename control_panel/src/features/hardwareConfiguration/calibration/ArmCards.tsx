/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useRef, useState } from 'react';
import { Button, Typography } from 'antd';
import type { CalibrationJoint, PluggedArm } from './calibrationModel.ts';
import { armMoved, describeArm, type ArmTone } from './armCards.ts';

const { Text } = Typography;

const GLOW_MS = 1500;

const TONE_COLOR: Record<ArmTone, string> = {
    ok: 'var(--color-status-active)',
    todo: 'var(--color-status-warning)',
    idle: 'var(--color-text-secondary)',
};

function useOpenArmMoving(joints: CalibrationJoint[]): boolean {
    const previous = useRef(joints);
    const [movedAt, setMovedAt] = useState(0);
    const [, setNow] = useState(0);
    useEffect(() => {
        if (armMoved(previous.current, joints)) setMovedAt(Date.now());
        previous.current = joints;
    }, [joints]);
    useEffect(() => {
        if (!movedAt) return;
        const timer = window.setTimeout(() => setNow(Date.now()), GLOW_MS);
        return () => window.clearTimeout(timer);
    }, [movedAt]);
    return movedAt > 0 && Date.now() - movedAt < GLOW_MS;
}

export interface ArmCardsProps {
    arms: PluggedArm[];
    joints: CalibrationJoint[];
    busy: boolean;
    onSelect: (serial: string) => void;
}

export const ArmCards: React.FC<ArmCardsProps> = ({ arms, joints, busy, onSelect }) => {
    const moving = useOpenArmMoving(joints);
    const anyOpen = arms.some((a) => a.open);
    // One arm plugged in needs no choosing: no multi-arm talk then.
    if (arms.length <= 1) return null;
    return (
        <div data-testid="arm-cards" style={{ margin: '12px 0' }}>
            <Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
                {anyOpen
                    ? 'This is the arm being calibrated. Move an arm by hand: if it is this one, its card lights up.'
                    : 'Several arms are plugged in: choose the follower to calibrate.'}
            </Text>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                {arms.map((arm) => {
                    const { title, note, tone } = describeArm(arm);
                    const lit = arm.open && moving;
                    return (
                        <div
                            key={arm.serial}
                            data-serial={arm.serial}
                            data-open={arm.open}
                            data-lit={lit}
                            className="chamfer-box"
                            style={{
                                flex: '1 1 200px',
                                padding: 12,
                                border: `2px solid ${lit ? 'var(--color-status-active)' : arm.open ? TONE_COLOR[tone] : 'var(--color-border)'}`,
                                boxShadow: lit ? '0 0 12px var(--color-status-active)' : 'none',
                                transition: 'box-shadow 150ms, border-color 150ms',
                            }}
                        >
                            <Text strong style={{ color: TONE_COLOR[tone] }}>{title}</Text>
                            {lit && <Text style={{ marginLeft: 8, color: 'var(--color-status-active)' }}>● moving</Text>}
                            <div style={{ fontSize: 12, margin: '4px 0' }}>{note}</div>
                            <Text type="secondary" style={{ fontSize: 11 }}>USB {arm.serial}</Text>
                            {!arm.open && (
                                <div style={{ marginTop: 8 }}>
                                    <Button size="small" disabled={busy} onClick={() => onSelect(arm.serial)}>
                                        Calibrate this arm instead
                                    </Button>
                                </div>
                            )}
                        </div>
                    );
                })}
            </div>
        </div>
    );
};

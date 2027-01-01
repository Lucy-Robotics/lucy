/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type ReactNode } from 'react';
import { Segmented, Typography } from 'antd';
import { sendEffects, type HidDevice } from './dualSenseDevice.ts';
import type { Effects, Rgb, TriggerEffect } from './dualsenseReport.ts';

const { Text } = Typography;
const TRIGGERS: { value: TriggerEffect; label: string }[] = [
    { value: 'free', label: 'Free' }, { value: 'stiff', label: 'Stiff' }, { value: 'click', label: 'Click' },
];
const PLAYERS = [0, 0b00100, 0b01010, 0b10101, 0b11011, 0b11111].map((value, player) => ({ value, label: player ? `${player}` : 'Off' }));
type Choices = Required<Effects> & Record<'l2' | 'r2', TriggerEffect>;
const START: Choices = { colour: [0, 0, 255], playerLights: 0, l2: 'free', r2: 'free' };

const toHex = (colour: Rgb) => `#${colour.map((part) => part.toString(16).padStart(2, '0')).join('')}`;
const toRgb = (hex: string) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16)) as unknown as Rgb;

const Setting = ({ label, children }: { label: string; children: ReactNode }) => (
    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <Text strong style={{ width: 120 }}>{label}</Text>
        {children}
    </div>
);

export function DualSenseEffects({ device }: { device: HidDevice }) {
    const [effects, setEffects] = useState(START);
    const change = (next: Partial<Choices>) => setEffects((current) => ({ ...current, ...next }));
    const touched = effects !== START;

    useEffect(() => {
        if (touched) sendEffects(device, effects);
    }, [device, effects, touched]);
    useEffect(() => {
        if (touched) return () => sendEffects(device, START);
    }, [device, touched]);

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <Setting label="Light">
                <input
                    type="color"
                    aria-label="Light bar colour"
                    value={toHex(effects.colour)}
                    onChange={(event) => change({ colour: toRgb(event.target.value) })}
                    style={{ width: 120, height: 24, padding: 0, background: 'transparent', border: 'none', cursor: 'pointer' }}
                />
            </Setting>
            <Setting label="Player lights">
                <Segmented aria-label="Player lights" options={PLAYERS} value={effects.playerLights} onChange={(playerLights) => change({ playerLights })} />
            </Setting>
            {(['l2', 'r2'] as const).map((trigger) => (
                <Setting key={trigger} label={trigger.toUpperCase()}>
                    <Segmented aria-label={trigger.toUpperCase()} options={TRIGGERS} value={effects[trigger]} onChange={(effect) => change({ [trigger]: effect })} />
                </Setting>
            ))}
        </div>
    );
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type ReactNode } from 'react';
import { Segmented, Typography } from 'antd';
import type { HidDevice } from './dualSenseDevice.ts';
import { pickLight, useLight } from './dualSenseLight.ts';
import type { Effects, Rgb } from './dualsenseReport.ts';
import { sendEffects } from './sendEffects.ts';
import { TriggerTest } from './TriggerTest.tsx';

const { Text } = Typography;
const PLAYERS = [0, 0b00100, 0b01010, 0b10101, 0b11011, 0b11111].map((value, player) => ({ value, label: player ? `${player}` : 'Off' }));
const START: Omit<Effects, 'colour'> = { l2: 'free', r2: 'free' };

const toHex = (colour: Rgb) => `#${colour.map((part) => part.toString(16).padStart(2, '0')).join('')}`;
const toRgb = (hex: string) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16)) as unknown as Rgb;

const Setting = ({ label, children }: { label: string; children: ReactNode }) => (
    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <Text strong style={{ whiteSpace: 'nowrap' }}>{label}</Text>
        {children}
    </div>
);

interface DualSenseEffectsProps {
    device: HidDevice;
    onMarks: (trigger: 'l2' | 'r2', marks: number[]) => void;
    children?: ReactNode;
}

export function DualSenseEffects({ device, onMarks, children }: DualSenseEffectsProps) {
    const colour = useLight();
    const [effects, setEffects] = useState(START);
    const change = (next: Partial<Effects>) => setEffects((current) => ({ ...current, ...next }));
    const touched = effects !== START;
    const isLit = !!effects.playerLights;

    useEffect(() => {
        if (touched) sendEffects(device, effects);
    }, [device, effects, touched]);
    useEffect(() => {
        if (!touched) return;
        const free = () => sendEffects(device, isLit ? { ...START, playerLights: 0 } : START);
        window.addEventListener('pagehide', free);
        return () => {
            window.removeEventListener('pagehide', free);
            free();
        };
    }, [device, touched, isLit]);
    useEffect(() => () => pickLight(null), []);

    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 24px' }}>
            <div style={{ flex: '1 1 220px', display: 'flex', flexWrap: 'wrap', alignItems: 'center', alignContent: 'flex-start', gap: '8px 24px' }}>
                <Setting label="Light">
                    <input
                        type="color"
                        aria-label="Light bar colour"
                        value={toHex(colour)}
                        onChange={(event) => pickLight(toRgb(event.target.value))}
                        style={{ width: 64, height: 24, padding: 0, background: 'transparent', border: 'none', cursor: 'pointer' }}
                    />
                </Setting>
                <Setting label="Player">
                    <Segmented size="small" aria-label="Player lights" options={PLAYERS} value={effects.playerLights ?? -1} onChange={(playerLights) => change({ playerLights })} />
                </Setting>
                <div style={{ flex: '1 1 100%' }}>{children}</div>
            </div>
            <div style={{ flex: '3 1 572px', display: 'flex', flexWrap: 'wrap', gap: '8px 24px' }}>
                {(['l2', 'r2'] as const).map((trigger) => (
                    <TriggerTest key={trigger} name={trigger.toUpperCase()} onChange={(effect, marks) => {
                        change({ [trigger]: effect });
                        onMarks(trigger, marks);
                    }} />
                ))}
            </div>
        </div>
    );
}

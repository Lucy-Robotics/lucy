/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type ReactNode } from 'react';
import { theme, Typography } from 'antd';
import { AXIS_ROW, AxisBar } from '../AxisBar.tsx';
import { BODY } from '../ControllerDrawing.tsx';
import type { HidDevice } from './dualSenseDevice.ts';
import { readSensors, tilt, TOUCHPAD, type DualSenseInput } from './sensorsReport.ts';

const { Text } = Typography;
const CALIBRATION_REPORT_ID = 0x05;
const HEIGHT = 80;
const FASTEST = 500;
const ROTATIONS = ['Pitch', 'Yaw', 'Roll'];
const AT_REST: DualSenseInput = { fingers: [], padPressed: false, acceleration: [0, 1, 0], rotation: [0, 0, 0] };

const Figure = ({ caption, wide, children }: { caption: string; wide?: boolean; children: ReactNode }) => (
    <div style={{ textAlign: 'center', flex: wide ? '1 0 100%' : undefined }}>
        {children}
        <Text type="secondary" style={{ display: 'block', whiteSpace: 'pre', fontVariantNumeric: 'tabular-nums' }}>{caption}</Text>
    </div>
);

const degrees = (value: number) => `${value}°`.padStart(5);

function useDualSenseSensors(device: HidDevice): DualSenseInput | null {
    const [input, setInput] = useState<DualSenseInput | null>(null);

    useEffect(() => {
        let frame = 0;
        let latest: DualSenseInput | null = null;
        const read = (event: Event) => {
            const { reportId, data } = event as Event & { reportId: number; data: DataView };
            const sensors = readSensors(reportId, data);
            if (!sensors) return;
            latest = sensors;
            frame ||= requestAnimationFrame(() => {
                frame = 0;
                setInput(latest);
            });
        };
        device.addEventListener('inputreport', read);
        device.receiveFeatureReport(CALIBRATION_REPORT_ID).catch(() => {});
        return () => {
            device.removeEventListener('inputreport', read);
            cancelAnimationFrame(frame);
        };
    }, [device]);

    return input;
}

export function DualSenseSensors({ device }: { device: HidDevice }) {
    const { token } = theme.useToken();
    const { fingers, padPressed, acceleration, rotation } = useDualSenseSensors(device) ?? AT_REST;
    const { pitch, roll } = tilt(acceleration);
    const line = { stroke: token.colorBorder, strokeWidth: 1.5 };

    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 8, flex: '0 1 288px' }}>
            <Figure caption="Touchpad">
                <svg viewBox={`0 0 ${TOUCHPAD.width} ${TOUCHPAD.height}`} height={HEIGHT} role="img" aria-label={padPressed ? 'Touchpad pressed' : 'Touchpad'}>
                    <rect width={TOUCHPAD.width} height={TOUCHPAD.height} rx={120} fill={padPressed ? token.colorPrimaryBg : token.colorFillSecondary} stroke={padPressed ? token.colorPrimary : token.colorBorder} strokeWidth={24} />
                    {fingers.map(({ x, y }, index) => <circle key={index} data-finger cx={x} cy={y} r={110} fill={token.colorPrimary} />)}
                </svg>
            </Figure>
            <Figure caption={`Tilt ${degrees(pitch)} ${degrees(roll)}`}>
                <svg
                    viewBox="0 0 240 174"
                    height={HEIGHT}
                    role="img"
                    aria-label="Tilt"
                    style={{ transform: `perspective(300px) rotateX(${-pitch}deg) rotateY(${roll}deg)` }}
                >
                    <path d={BODY} fill={token.colorFillSecondary} {...line} />
                    <rect x={92} y={44} width={56} height={34} rx={6} fill={token.colorPrimary} />
                </svg>
            </Figure>
            <Figure caption="Rotation (°/s)" wide>
                <svg viewBox={`0 0 240 ${3 * AXIS_ROW}`} width="100%" role="img" aria-label="Rotation speed">
                    {rotation.map((speed, index) => (
                        <AxisBar key={ROTATIONS[index]} y={index * AXIS_ROW} label={ROTATIONS[index]} value={speed / FASTEST} text={speed.toFixed(0)} />
                    ))}
                </svg>
            </Figure>
        </div>
    );
}

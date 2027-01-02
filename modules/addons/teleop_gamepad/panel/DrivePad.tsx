/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties, PointerEvent } from 'react';
import { theme } from 'antd';
import { padFractions } from './drivePad.ts';
import type { DriveKey } from './driveKeys.ts';
import type { DriveFractions } from './panelJoy.ts';

interface DrivePadProps {
    disabled: boolean;
    /** Null while the pad itself is not dragged. */
    value: DriveFractions | null;
    /** Where the knob stands: the drag, the keyboard or the gamepad. */
    shown: DriveFractions | null;
    driving: boolean;
    held: ReadonlySet<DriveKey>;
    onChange: (value: DriveFractions | null) => void;
}

const LETTERS: [DriveKey, string, CSSProperties][] = [
    ['forward', 'W', { top: 0, left: '50%', transform: 'translateX(-50%)' }],
    ['left', 'A', { left: 0, top: '50%', transform: 'translateY(-50%)' }],
    ['reverse', 'S', { bottom: 0, left: '50%', transform: 'translateX(-50%)' }],
    ['right', 'D', { right: 0, top: '50%', transform: 'translateY(-50%)' }],
];

/** Drag to drive, up is forward: pressing is the deadman and releasing springs back to the center. */
export function DrivePad({ disabled, value, shown, driving, held, onChange }: DrivePadProps) {
    const { token } = theme.useToken();
    const move = (event: PointerEvent<HTMLDivElement>) =>
        onChange(padFractions(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY));
    const release = () => onChange(null);
    const knob = shown ?? { throttle: 0, steering: 0 };

    return (
        <div style={{ position: 'relative', width: '100%', maxWidth: 316, margin: '0 auto', padding: 18, boxSizing: 'border-box' }}>
            {LETTERS.map(([key, letter, place]) => (
                <span
                    key={key}
                    aria-hidden
                    style={{
                        position: 'absolute',
                        ...place,
                        fontSize: token.fontSizeSM,
                        lineHeight: '18px',
                        color: held.has(key) ? token.colorPrimary : token.colorTextTertiary,
                        pointerEvents: 'none',
                        userSelect: 'none',
                    }}
                >
                    {letter}
                </span>
            ))}
            <div
                role="application"
                aria-label="Drive pad"
                aria-disabled={disabled}
                onPointerDown={(event) => {
                    event.currentTarget.setPointerCapture?.(event.pointerId);
                    move(event);
                }}
                onPointerMove={(event) => value && move(event)}
                onPointerUp={release}
                onPointerCancel={release}
                onLostPointerCapture={release}
                style={{
                    position: 'relative',
                    width: '100%',
                    aspectRatio: '1',
                    borderRadius: '50%',
                    border: `2px solid ${driving ? token.colorPrimary : token.colorBorder}`,
                    background: token.colorFillQuaternary,
                    touchAction: 'none',
                    userSelect: 'none',
                    cursor: disabled ? 'not-allowed' : 'grab',
                    opacity: disabled ? 0.5 : 1,
                }}
            >
                <div
                    style={{
                        position: 'absolute',
                        width: '24%',
                        height: '24%',
                        left: `${38 - knob.steering * 38}%`,
                        top: `${38 - knob.throttle * 38}%`,
                        borderRadius: '50%',
                        background: driving ? token.colorPrimary : token.colorTextTertiary,
                        pointerEvents: 'none',
                    }}
                />
            </div>
        </div>
    );
}

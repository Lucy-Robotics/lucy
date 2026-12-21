/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { PointerEvent } from 'react';
import { theme } from 'antd';
import { padFractions } from './drivePad.ts';
import type { DriveFractions } from './panelJoy.ts';

interface DrivePadProps {
    disabled: boolean;
    /** Null while the pad itself is not dragged. */
    value: DriveFractions | null;
    /** Where the knob stands: the drag, the keyboard or the gamepad. */
    shown: DriveFractions | null;
    driving: boolean;
    onChange: (value: DriveFractions | null) => void;
}

/** Drag to drive, up is forward: pressing is the deadman and releasing springs back to the center. */
export function DrivePad({ disabled, value, shown, driving, onChange }: DrivePadProps) {
    const { token } = theme.useToken();
    const move = (event: PointerEvent<HTMLDivElement>) =>
        onChange(padFractions(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY));
    const release = () => onChange(null);
    const knob = shown ?? { throttle: 0, steering: 0 };

    return (
        <div
            role="application"
            aria-label="Drive pad"
            aria-disabled={disabled}
            onPointerDown={disabled ? undefined : (event) => {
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
                maxWidth: 280,
                aspectRatio: '1',
                margin: '0 auto',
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
                    background: driving ? token.colorPrimary : token.colorTextQuaternary,
                    pointerEvents: 'none',
                }}
            />
        </div>
    );
}

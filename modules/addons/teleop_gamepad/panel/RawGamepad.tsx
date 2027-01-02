/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { theme, Tooltip } from 'antd';
import { AXIS_ROW, AxisBar } from './AxisBar.tsx';
import type { JoyState } from './bindings.ts';
import { TOOLTIP_Z_INDEX } from './tooltip.ts';

const BUTTONS_PER_ROW = 8;
const BUTTON_ROW = 26;

interface RawGamepadProps {
    hint: (inputs: { buttons?: number[]; axes?: number[] }) => string;
    joy?: JoyState | null;
    width: number | string;
}

export function RawGamepad({ hint, joy, width }: RawGamepadProps) {
    const { token } = theme.useToken();
    const { buttons, axes } = joy ?? { buttons: [], axes: [] };
    const axesTop = 10 + Math.ceil(buttons.length / BUTTONS_PER_ROW) * BUTTON_ROW;

    return (
        <svg viewBox={`0 0 240 ${axesTop + axes.length * AXIS_ROW}`} width={width} role="img" aria-label="Raw gamepad values">
            {buttons.map((on, index) => {
                const x = 20 + (index % BUTTONS_PER_ROW) * 28;
                const y = 14 + Math.floor(index / BUTTONS_PER_ROW) * BUTTON_ROW;
                return (
                    <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`b${index}`} title={hint({ buttons: [index] })}><g data-button={index} data-on={!!on}>
                        <circle cx={x} cy={y} r={10} fill={on ? token.colorPrimary : token.colorFillSecondary} />
                        <text x={x} y={y + 3} fontSize={8} textAnchor="middle" fill={on ? token.colorTextLightSolid : token.colorText}>{index}</text>
                    </g></Tooltip>
                );
            })}
            {axes.map((value, index) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`a${index}`} title={hint({ axes: [index] })}><g data-axis={index}>
                    <AxisBar y={axesTop + index * AXIS_ROW} label={`${index}`} value={value} text={value.toFixed(2)} />
                </g></Tooltip>
            ))}
        </svg>
    );
}

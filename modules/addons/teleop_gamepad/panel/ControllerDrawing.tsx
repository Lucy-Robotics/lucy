/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { theme, Tooltip } from 'antd';
import type { Controls, JoyState } from './bindings.ts';
import { TOOLTIP_Z_INDEX } from './tooltip.ts';
import { inputHint } from './inputHint.ts';
import { axisName, buttonName, type ControllerId, type ControllerProfile } from './controllers.ts';

interface Point { index: number; x: number; y: number }
interface Stick { x: number; y: number; axes: [number, number]; press: number }
interface PadLayout {
    small: Point[];
    sticks: Stick[];
    dpad: { x: number; y: number };
}

const FACE: Point[] = [{ index: 3, x: 182, y: 56 }, { index: 2, x: 168, y: 70 }, { index: 1, x: 196, y: 70 }, { index: 0, x: 182, y: 84 }];
const SHOULDERS: Point[] = [{ index: 9, x: 62, y: 17 }, { index: 10, x: 178, y: 17 }];
const TRIGGERS: Point[] = [{ index: 4, x: 62, y: 3 }, { index: 5, x: 178, y: 3 }];
const DPAD_ARMS: Point[] = [{ index: 11, x: -5, y: -17 }, { index: 12, x: -5, y: 7 }, { index: 13, x: -17, y: -5 }, { index: 14, x: 7, y: -5 }];
const LAYOUTS: Record<Exclude<ControllerId, 'generic'>, PadLayout> = {
    xbox: {
        small: [{ index: 4, x: 104, y: 66 }, { index: 6, x: 136, y: 66 }, { index: 5, x: 120, y: 50 }],
        sticks: [{ x: 60, y: 70, axes: [0, 1], press: 7 }, { x: 148, y: 108, axes: [2, 3], press: 8 }],
        dpad: { x: 92, y: 108 },
    },
    playstation: {
        small: [{ index: 4, x: 96, y: 54 }, { index: 6, x: 144, y: 54 }, { index: 5, x: 120, y: 104 }],
        sticks: [{ x: 92, y: 108, axes: [0, 1], press: 7 }, { x: 148, y: 108, axes: [2, 3], press: 8 }],
        dpad: { x: 60, y: 70 },
    },
};
const BODY = 'M76 36 Q120 30 164 36 C196 38 210 50 217 78 L232 132 C238 154 232 170 216 171 C202 172 194 162 186 150 '
    + 'C180 140 172 136 160 136 H80 C68 136 60 140 54 150 C46 162 38 172 24 171 C8 170 2 154 8 132 L23 78 C30 50 44 38 76 36 Z';
const DPAD = 'M-5 -17 H5 V-5 H17 V5 H5 V17 H-5 V5 H-17 V-5 H-5 Z';
const STICK_RADIUS = 13;
const STICK_TRAVEL = 8;

interface ControllerDrawingProps {
    profile: ControllerProfile;
    controls: Controls;
    joy?: JoyState | null;
    width?: number | string;
}

export function ControllerDrawing({ profile, controls, joy, width = '100%' }: ControllerDrawingProps) {
    const { token } = theme.useToken();
    const button = (index: number) => !!joy?.buttons[index];
    const axis = (index: number) => joy?.axes[index] ?? 0;
    const fill = (on: boolean) => (on ? token.colorPrimary : token.colorFillSecondary);
    const ink = (on: boolean) => (on ? token.colorTextLightSolid : token.colorText);
    const pulled = (index: number) => (joy ? Math.max(0, 0 - axis(index)) : 0);
    const line = { stroke: token.colorBorder, strokeWidth: 1.5 };
    const label = (index: number) => profile.glyphs[index] ?? buttonName(profile, index);

    const hint = (inputs: { buttons?: number[]; axes?: number[] }, name?: string) => inputHint(profile, controls, inputs, name);

    if (profile.id === 'generic') return <GenericDrawing hint={hint} joy={joy} width={width} fill={fill} ink={ink} />;
    const layout = LAYOUTS[profile.id];

    return (
        <svg viewBox="0 0 240 174" width={width} role="img" aria-label={`${profile.name} gamepad`}>
            <path d={BODY} fill={token.colorBgContainer} {...line} />
            {TRIGGERS.map(({ index, x, y }) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`t${index}`} title={hint({ axes: [index] })}><g>
                    <rect x={x - 18} y={y} width={36} height={10} rx={3} fill={fill(false)} {...line} />
                    {/* Triggers rest at 0 and read -1 fully pressed. */}
                    <rect x={x - 18} y={y} width={36 * pulled(index)} height={10} rx={3} fill={token.colorPrimary} />
                    <text x={x} y={y + 7.5} fontSize={7} textAnchor="middle" fill={ink(pulled(index) > 0.5)}>{axisName(profile, index)}</text>
                </g></Tooltip>
            ))}
            {SHOULDERS.map(({ index, x, y }) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`s${index}`} title={hint({ buttons: [index] })}><g>
                    <rect x={x - 20} y={y} width={40} height={9} rx={4} fill={fill(button(index))} {...line} />
                    <text x={x} y={y + 7} fontSize={7} textAnchor="middle" fill={ink(button(index))}>{label(index)}</text>
                </g></Tooltip>
            ))}
            {layout.sticks.map(({ x, y, axes: [h, v], press }) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`k${press}`} title={hint({ axes: [h, v], buttons: [press] }, h === 0 ? 'Left stick' : 'Right stick')}><g>
                    <circle cx={x} cy={y} r={STICK_RADIUS} fill={fill(false)} {...line} />
                    <circle
                        cx={x - axis(h) * STICK_TRAVEL}
                        cy={y - axis(v) * STICK_TRAVEL}
                        r={7}
                        fill={button(press) ? token.colorPrimary : token.colorTextTertiary}
                    />
                </g></Tooltip>
            ))}
            <Tooltip zIndex={TOOLTIP_Z_INDEX} title={hint({ buttons: DPAD_ARMS.map(({ index }) => index) }, 'D-pad')}><g transform={`translate(${layout.dpad.x} ${layout.dpad.y})`}>
                <path d={DPAD} fill={fill(false)} {...line} />
                {DPAD_ARMS.map(({ index, x, y }) => button(index) && (
                    <rect key={`d${index}`} x={x} y={y} width={10} height={10} fill={fill(true)} />
                ))}
            </g></Tooltip>
            {layout.small.map(({ index, x, y }) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`m${index}`} title={hint({ buttons: [index] })}>
                    <rect x={x - 6} y={y - 3} width={12} height={6} rx={3} fill={fill(button(index))} {...line} />
                </Tooltip>
            ))}
            {FACE.map(({ index, x, y }) => (
                <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`f${index}`} title={hint({ buttons: [index] })}><g>
                    <circle cx={x} cy={y} r={7} fill={fill(button(index))} {...line} />
                    <text x={x} y={y + 3} fontSize={8} textAnchor="middle" fill={ink(button(index))}>{label(index)}</text>
                </g></Tooltip>
            ))}
        </svg>
    );
}

const GENERIC_BUTTONS = 12;
const GENERIC_AXES = 8;

function GenericDrawing({ hint, joy, width, fill, ink }: {
    hint: (inputs: { buttons?: number[]; axes?: number[] }) => string;
    joy?: JoyState | null;
    width: number | string;
    fill: (on: boolean) => string;
    ink: (on: boolean) => string;
}) {
    const buttons = Math.max(GENERIC_BUTTONS, joy?.buttons.length ?? 0);
    const axes = Math.max(GENERIC_AXES, joy?.axes.length ?? 0);
    return (
        <svg viewBox="0 0 240 152" width={width} role="img" aria-label="Other gamepad">
            {Array.from({ length: buttons }, (_, index) => {
                const on = !!joy?.buttons[index];
                const x = 20 + (index % 8) * 28;
                const y = 18 + Math.floor(index / 8) * 26;
                return (
                    <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`b${index}`} title={hint({ buttons: [index] })}><g>
                        <circle cx={x} cy={y} r={10} fill={fill(on)} />
                        <text x={x} y={y + 3} fontSize={8} textAnchor="middle" fill={ink(on)}>{index}</text>
                    </g></Tooltip>
                );
            })}
            {Array.from({ length: axes }, (_, index) => {
                const value = Math.max(-1, Math.min(1, joy?.axes[index] ?? 0));
                const y = 76 + index * 9;
                return (
                    <Tooltip zIndex={TOOLTIP_Z_INDEX} key={`a${index}`} title={hint({ axes: [index] })}><g>
                        <text x={8} y={y + 6} fontSize={7} fill={ink(false)}>{index}</text>
                        <rect x={20} y={y} width={200} height={6} rx={3} fill={fill(false)} />
                        <rect x={120 + Math.min(0, value) * 100} y={y} width={Math.abs(value) * 100} height={6} fill={fill(true)} />
                    </g></Tooltip>
                );
            })}
        </svg>
    );
}

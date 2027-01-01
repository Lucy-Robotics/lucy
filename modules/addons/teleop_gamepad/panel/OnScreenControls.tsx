/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties, ReactNode } from 'react';
import { Button, Typography } from 'antd';
import { CloseOutlined } from '@ant-design/icons';
import { axisName, buttonName, controllerProfile } from './controllers.ts';
import type { DriveStatus } from './gamepadNode.ts';
import { actionsOf, inputHint } from './inputHint.ts';
import { PadButton, PadStick, PadTrigger } from './PadControls.tsx';
import { commandFromJoy, type DriveControls } from './panelJoy.ts';
import { joyFromTouches, NO_TOUCH } from './touchJoy.ts';
import { useMedia } from './useMedia.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';
import { useTouches } from './useTouches.ts';

const { Text } = Typography;

const WIDE: CSSProperties = {
    gridTemplateColumns: 'clamp(56px, 10vw, 88px) 1.5fr 1fr 1fr 1.5fr clamp(56px, 10vw, 88px)',
    gridTemplateRows: '48px 40px minmax(0, 1fr)',
    gridTemplateAreas: '"lt lb bar bar rb rt" "lt ls menu menu face rt" "lt ls dpad rs face rt"',
};
const TALL: CSSProperties = {
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)',
    gridTemplateRows: '44px 40px minmax(0, 1fr) 48px minmax(0, 0.8fr) minmax(0, 1.2fr)',
    gridTemplateAreas: '"bar bar" "menu menu" "dpad rs" "lb rb" "lt rt" "ls face"',
};
const NO_SELECTION: CSSProperties = { touchAction: 'none', userSelect: 'none', WebkitUserSelect: 'none', WebkitTouchCallout: 'none' } as CSSProperties;
const FACE = { up: 3, left: 2, right: 1, down: 0 };
const DPAD = { up: 11, left: 13, right: 14, down: 12 };
const DPAD_ARROWS: Record<number, string> = { 11: '▲', 12: '▼', 13: '◀', 14: '▶' };

const Square = ({ area, children, style }: { area: string; children: ReactNode; style?: CSSProperties }) => (
    <div style={{ gridArea: area, containerType: 'size', display: 'grid', placeItems: 'center' }}>
        <div style={{ width: 'min(100cqw, 100cqh)', aspectRatio: '1', ...style }}>{children}</div>
    </div>
);

interface OnScreenControlsProps {
    status: DriveStatus;
    controls: DriveControls;
    isSending: boolean;
    live: boolean;
    onClose?: () => void;
}

export function OnScreenControls({ status, controls, isSending, live, onClose }: OnScreenControlsProps) {
    const tall = useMedia('(orientation: portrait), (max-width: 560px)');
    const { touches, hold } = useTouches();
    const joy = joyFromTouches(touches, controls.deadman);
    usePanelJoyPublisher(live ? joy : null, joyFromTouches(NO_TOUCH, controls.deadman));

    const profile = controllerProfile(status.controller === 'playstation' ? 'playstation' : 'xbox');
    const describe = (inputs: { buttons?: number[]; axes?: number[] }, name?: string) =>
        ({ hint: inputHint(profile, status.actions, controls, inputs, name), action: actionsOf(status.actions, controls, inputs) });

    const button = (index: number, style: CSSProperties, fontSize?: number) => (
        <PadButton
            key={index}
            {...describe({ buttons: [index] })}
            handlers={hold({ button: index })}
            label={profile.glyphs[index] ?? DPAD_ARROWS[index] ?? buttonName(profile, index)}
            on={!!joy.buttons[index]}
            fontSize={fontSize}
            style={style}
        />
    );
    const cluster = (area: string, { up, left, right, down }: typeof FACE) => (
        <Square area={area} style={{ display: 'grid', gridTemplate: 'repeat(3, minmax(0, 1fr)) / repeat(3, minmax(0, 1fr))' }}>
            {button(up, { gridArea: '1 / 2' }, 16)}
            {button(left, { gridArea: '2 / 1' }, 16)}
            {button(right, { gridArea: '2 / 3' }, 16)}
            {button(down, { gridArea: '3 / 2' }, 16)}
        </Square>
    );
    const trigger = (area: string, axis: 4 | 5) => (
        <PadTrigger
            {...describe({ axes: [axis] })}
            handlers={hold({ trigger: axis })}
            label={axisName(profile, axis)}
            pulled={0 - joy.axes[axis]}
            style={{ gridArea: area }}
        />
    );
    const stick = (area: string, axis: 0 | 2, name: string) => (
        <Square area={area}>
            <PadStick
                {...describe({ axes: [axis, axis + 1] }, name)}
                handlers={hold({ stick: axis })}
                held={[...touches.values()].some(({ input }) => 'stick' in input && input.stick === axis)}
                x={joy.axes[axis]}
                y={joy.axes[axis + 1]}
            />
        </Square>
    );

    const state = !isSending ? 'Take control to drive.'
        : !status.enabled ? 'Waiting for the robot to arm the drive.'
            : status.source === 'car' ? 'The robot follows its own gamepad.'
                : `${commandFromJoy(joy, controls, status, status.boosting).speed.toFixed(2)} m/s`;

    const height = onClose ? '100%' : tall ? 600 : 'clamp(320px, 56vh, 400px)';

    return (
        <div
            onContextMenu={(event) => event.preventDefault()}
            style={{ display: 'grid', gap: 10, height, ...(tall ? TALL : WIDE), ...NO_SELECTION }}
        >
            <div style={{ gridArea: 'bar', display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text aria-label="State" style={{ flex: 1, textAlign: 'center', fontVariantNumeric: 'tabular-nums' }}>{state}</Text>
                {onClose && (
                    <Button autoFocus aria-label="Close the on-screen gamepad" icon={<CloseOutlined />} style={{ flex: '0 0 44px', height: 44 }} onClick={onClose} />
                )}
            </div>
            <div style={{ gridArea: 'menu', display: 'flex', gap: 10 }}>
                {[4, 5, 6].map((index) => button(index, { flex: 1 }, 12))}
            </div>
            {trigger('lt', 4)}
            {trigger('rt', 5)}
            {button(9, { gridArea: 'lb' })}
            {button(10, { gridArea: 'rb' })}
            {stick('ls', 0, 'Left stick')}
            {stick('rs', 2, 'Right stick')}
            {cluster('dpad', DPAD)}
            {cluster('face', FACE)}
        </div>
    );
}

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties, ReactNode } from 'react';
import { Typography } from 'antd';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { axisName, buttonName, controllerProfile } from './controllers.ts';
import { isDriveStatus, type GamepadStatus } from './gamepadNode.ts';
import { actionsOf, inputHint } from './inputHint.ts';
import { heldPulls } from './jointSpeeds.ts';
import { PadButton, PadStick, PadTrigger } from './PadControls.tsx';
import { commandFromJoy } from './panelJoy.ts';
import { useScreenJoy } from './screenJoy.ts';
import { joyFromTouches, NO_TOUCH } from './touchJoy.ts';
import { usePageVisible } from './usePageVisible.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';
import { useTouches } from './useTouches.ts';

const { Text } = Typography;

const LAYOUT: CSSProperties = {
    display: 'grid',
    gap: 8,
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 2.4fr) minmax(0, 1fr)',
    gridTemplateRows: 'clamp(48px, 18%, 72px) 44px minmax(0, 1fr)',
    gridTemplateAreas: '"lt bar rt" "lb menu rb" "pads pads pads"',
};
const NO_SELECTION: CSSProperties = { touchAction: 'none', userSelect: 'none', WebkitUserSelect: 'none', WebkitTouchCallout: 'none' } as CSSProperties;
const FACE = { up: 3, left: 2, right: 1, down: 0 };
const DPAD = { up: 11, left: 13, right: 14, down: 12 };
const DPAD_ARROWS: Record<number, string> = { 11: '▲', 12: '▼', 13: '◀', 14: '▶' };

const Square = ({ side, children, style }: { side: 'start' | 'end'; children: ReactNode; style?: CSSProperties }) => (
    <div style={{ containerType: 'size', display: 'grid', placeItems: `center ${side}` }}>
        <div style={{ width: 'min(100cqw, 100cqh)', aspectRatio: '1', ...style }}>{children}</div>
    </div>
);

const Half = ({ children }: { children: ReactNode[] }) => (
    <div style={{ display: 'grid', gap: 12, gridTemplateColumns: `repeat(${children.filter(Boolean).length || 1}, minmax(0, 1fr))` }}>{children}</div>
);

export interface OnScreenControlsProps {
    status: GamepadStatus;
    joints: JointControlState[];
    isSending: boolean;
    fine: boolean;
    sideways?: boolean;
    height?: CSSProperties['height'];
    bar?: ReactNode;
}

export function OnScreenControls(props: OnScreenControlsProps) {
    const { status, isSending } = props;
    const live = usePageVisible() && isSending && (!isDriveStatus(status) || status.enabled);
    return <Pad key={String(live)} {...props} live={live} />;
}

function Pad({ status, joints, isSending, fine, sideways = false, height = '100%', bar, live }: OnScreenControlsProps & { live: boolean }) {
    const { actions, controls } = status;
    const { touches, hold } = useTouches(sideways);
    const rest = {
        deadman: controls.deadman as number,
        movers: actions.flatMap(({ action, input, joint, along }) => (input === 'button' && (joint || along) ? controls[action] as number ?? [] : [])),
        pulls: heldPulls(controls, actions, joints),
    };
    const joy = joyFromTouches(touches, rest);
    const drive = isDriveStatus(status) ? status : null;
    useScreenJoy(live ? joy : null);
    usePanelJoyPublisher(live && drive ? joy : null, joyFromTouches(NO_TOUCH, rest));

    const profile = controllerProfile(status.controller === 'playstation' ? 'playstation' : 'xbox');
    const describe = (inputs: { buttons?: number[]; axes?: number[] }, name?: string) =>
        ({ hint: inputHint(profile, actions, controls, inputs, name), action: actionsOf(actions, controls, inputs) });

    const button = (index: number, style: CSSProperties, round = false) => {
        const described = describe({ buttons: [index] });
        return described.action && (
            <PadButton
                key={index}
                {...described}
                handlers={hold({ button: index })}
                label={profile.glyphs[index] ?? DPAD_ARROWS[index] ?? buttonName(profile, index)}
                on={!!joy.buttons[index] || (fine && controls.fine === index)}
                round={round}
                style={style}
            />
        );
    };
    const cluster = (side: 'start' | 'end', { up, left, right, down }: typeof FACE, round = false) => {
        const buttons = [
            button(up, { gridArea: '1 / 2' }, round), button(left, { gridArea: '2 / 1' }, round),
            button(right, { gridArea: '2 / 3' }, round), button(down, { gridArea: '3 / 2' }, round),
        ];
        return buttons.some(Boolean) && (
            <Square key={`cluster ${up}`} side={side} style={{ display: 'grid', gap: 2, gridTemplate: 'repeat(3, minmax(0, 1fr)) / repeat(3, minmax(0, 1fr))' }}>
                {buttons}
            </Square>
        );
    };
    const trigger = (area: string, axis: 4 | 5) => {
        const described = describe({ axes: [axis] });
        const pulled = 0 - joy.axes[axis];
        return described.action && (
            <PadTrigger {...described} handlers={hold({ trigger: axis }, rest.pulls[axis] && pulled)} label={axisName(profile, axis)} pulled={pulled} style={{ gridArea: area }} />
        );
    };
    const stick = (side: 'start' | 'end', axis: 0 | 2, name: string) => {
        const described = describe({ axes: [axis, axis + 1] }, name);
        return described.action && (
            <Square key={name} side={side}>
                <PadStick
                    {...described}
                    handlers={hold({ stick: axis })}
                    held={[...touches.values()].some(({ input }) => 'stick' in input && input.stick === axis)}
                    x={joy.axes[axis]}
                    y={joy.axes[axis + 1]}
                />
            </Square>
        );
    };

    const waiting = drive ? 'Take control to drive.' : 'Take control to move the robot.';
    const state = !isSending ? (bar ? '' : waiting)
        : !drive ? ''
            : !drive.enabled ? 'Waiting for the robot to arm the drive.'
                : drive.source === 'car' ? 'The robot follows its own gamepad.'
                    : `${commandFromJoy(joy, drive.controls, drive, drive.boosting).speed.toFixed(2)} m/s`;

    return (
        <div onContextMenu={(event) => event.preventDefault()} style={{ ...LAYOUT, height, ...NO_SELECTION }}>
            {trigger('lt', 4)}
            <div style={{ gridArea: 'bar', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, minWidth: 0 }}>{bar}</div>
            {trigger('rt', 5)}
            {button(9, { gridArea: 'lb' })}
            <div style={{ gridArea: 'menu', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                {[4, 5, 6].map((index) => button(index, { flex: '0 1 96px', height: '100%' }))}
                {state && <Text aria-label="State" style={{ textAlign: 'center', fontVariantNumeric: 'tabular-nums' }}>{state}</Text>}
            </div>
            {button(10, { gridArea: 'rb' })}
            <div style={{ gridArea: 'pads', display: 'grid', gap: 24, gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
                <Half>{[stick('start', 0, 'Left stick'), cluster('start', DPAD)]}</Half>
                <Half>{[cluster('end', FACE, true), stick('end', 2, 'Right stick')]}</Half>
            </div>
        </div>
    );
}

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
import { jawGoals } from './jointSpeeds.ts';
import { PadButton, PadStick, PadTrigger } from './PadControls.tsx';
import { commandFromJoy } from './panelJoy.ts';
import { useScreenJoy } from './screenJoy.ts';
import { fingerOn, joyFromTouches, NO_TOUCH } from './touchJoy.ts';
import { useMedia } from './useMedia.ts';
import { usePageVisible } from './usePageVisible.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';
import { useTouches } from './useTouches.ts';

const { Text } = Typography;

const WIDE: CSSProperties = {
    gridTemplateColumns: 'clamp(56px, 10%, 88px) 1.25fr 1.15fr 1.15fr 1.25fr clamp(56px, 10%, 88px)',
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

export interface OnScreenControlsProps {
    status: GamepadStatus;
    joints: JointControlState[];
    isSending: boolean;
    fine: boolean;
    fillsScreen?: boolean;
    close?: ReactNode;
    robotName?: string;
    alerts?: ReactNode;
    takeControl?: ReactNode;
}

export function OnScreenControls(props: OnScreenControlsProps) {
    const { status, isSending } = props;
    const live = usePageVisible() && isSending && (!isDriveStatus(status) || status.enabled);
    return <Pad key={String(live)} {...props} live={live} />;
}

function Pad({ status, joints, isSending, fine, fillsScreen = false, close, robotName = '', alerts, takeControl, live }: OnScreenControlsProps & { live: boolean }) {
    const { actions, controls } = status;
    const tall = useMedia('(orientation: portrait), (max-width: 560px)');
    const { touches, isLifted, hold } = useTouches();
    const rest = {
        deadman: controls.deadman as number,
        movers: actions.flatMap(({ action, input, joint, along }) => (input === 'button' && (joint || along) ? controls[action] as number ?? [] : [])),
        jaws: jawGoals(controls, actions, joints),
    };
    const joy = joyFromTouches(touches, rest);
    const drive = isDriveStatus(status) ? status : null;
    useScreenJoy(live ? { ...joy, isLifted } : null);
    usePanelJoyPublisher(live && drive ? joy : null, joyFromTouches(NO_TOUCH, rest));

    const profile = controllerProfile(status.controller === 'playstation' ? 'playstation' : 'xbox');
    const describe = (inputs: { buttons?: number[]; axes?: number[] }, name?: string) =>
        ({ hint: inputHint(profile, actions, controls, inputs, name), action: actionsOf(actions, controls, inputs) });

    const button = (index: number, style: CSSProperties) => (
        <PadButton
            key={index}
            {...describe({ buttons: [index] })}
            handlers={hold({ button: index })}
            label={profile.glyphs[index] ?? DPAD_ARROWS[index] ?? buttonName(profile, index)}
            on={!!joy.buttons[index] || (fine && controls.fine === index)}
            style={style}
        />
    );
    const cluster = (area: string, { up, left, right, down }: typeof FACE) => (
        <Square area={area} style={{ display: 'grid', gridTemplate: 'repeat(3, minmax(0, 1fr)) / repeat(3, minmax(0, 1fr))' }}>
            {button(up, { gridArea: '1 / 2' })}
            {button(left, { gridArea: '2 / 1' })}
            {button(right, { gridArea: '2 / 3' })}
            {button(down, { gridArea: '3 / 2' })}
        </Square>
    );
    const trigger = (area: string, axis: 4 | 5) => {
        const closed = rest.jaws[axis]?.closed;
        return (
            <PadTrigger
                {...describe({ axes: [axis] })}
                handlers={hold({ trigger: axis }, closed)}
                label={axisName(profile, axis)}
                pulled={closed ?? 0 - joy.axes[axis]}
                finger={closed === undefined ? null : fingerOn(touches, axis, rest.jaws)}
                style={{ gridArea: area }}
            />
        );
    };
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

    const waiting = drive ? 'Take control to drive.' : 'Take control to move the robot.';
    const state = !isSending ? waiting
        : !drive ? robotName
            : !drive.enabled ? 'Waiting for the robot to arm the drive.'
                : drive.source === 'car' ? 'The robot follows its own gamepad.'
                    : `${commandFromJoy(joy, drive.controls, drive, drive.boosting).speed.toFixed(2)} m/s`;

    const height = fillsScreen ? '100%' : tall ? 600 : 'clamp(320px, 56vh, 400px)';

    return (
        <div onContextMenu={(event) => event.preventDefault()} style={{ display: 'grid', gap: 10, height, ...(tall ? TALL : WIDE), ...NO_SELECTION }}>
            <div style={{ gridArea: 'bar', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
                {isSending || !takeControl
                    ? <Text aria-label="State" style={{ flex: 1, textAlign: 'center', fontVariantNumeric: 'tabular-nums' }}>{state}</Text>
                    : takeControl}
                {close}
                <div style={{ position: 'absolute', top: '100%', zIndex: 1 }}>{alerts}</div>
            </div>
            <div style={{ gridArea: 'menu', display: 'flex', gap: 10 }}>
                {[4, 5, 6].map((index) => button(index, { flex: 1 }))}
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

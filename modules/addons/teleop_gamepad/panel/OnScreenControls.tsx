/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState, type CSSProperties, type ReactNode } from 'react';
import { Button, Typography } from 'antd';
import { InfoCircleOutlined } from '@ant-design/icons';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { axisOf } from './bindings.ts';
import { axisName, buttonName, controllerProfile } from './controllers.ts';
import { isDriveStatus, type GamepadStatus } from './gamepadNode.ts';
import { actionsOf, inputHint } from './inputHint.ts';
import { jawGoals } from './jointSpeeds.ts';
import { PadButton, PadStick, PadTrigger } from './PadControls.tsx';
import { commandFromJoy } from './panelJoy.ts';
import { useScreenJoy } from './screenJoy.ts';
import { fingerOn, joyFromTouches, NO_TOUCH, stickAxes } from './touchJoy.ts';
import { useMedia } from './useMedia.ts';
import { usePageVisible } from './usePageVisible.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';
import { useTouches, type Turn } from './useTouches.ts';

const { Text } = Typography;

const WIDE: CSSProperties = {
    gridTemplateColumns: 'clamp(56px, 10%, 88px) 1.25fr 1.15fr 1.15fr 1.25fr clamp(56px, 10%, 88px)',
    gridTemplateRows: '48px 40px minmax(0, 1fr)',
    gridTemplateAreas: '"lt top top top top rt" "lt ls menu menu face rt" "lt ls dpad rs face rt"',
};
const TALL: CSSProperties = {
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)',
    gridTemplateRows: '44px 40px minmax(0, 0.8fr) 48px minmax(0, 1fr) minmax(0, 1.1fr)',
    gridTemplateAreas: '"bar bar" "menu menu" "lt rt" "lb rb" "dpad rs" "ls face"',
};
const ACTIONS_KEY = 'lucy_gamepad_actions';
export const BAR_BUTTON: CSSProperties = { flex: '0 1 40px', minWidth: 0, height: 44 };
const NO_SELECTION: CSSProperties = { touchAction: 'none', userSelect: 'none', WebkitUserSelect: 'none', WebkitTouchCallout: 'none' } as CSSProperties;
const FACE = { up: 3, left: 2, right: 1, down: 0 };
const DPAD = { up: 11, left: 13, right: 14, down: 12 };
const MENU = [4, 5, 6];
const PLACED = [...MENU, ...Object.values(FACE), ...Object.values(DPAD), 9, 10];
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
    layout?: 'tall' | 'wide';
    turned?: Turn;
    buttons?: ReactNode;
    alerts?: ReactNode;
    controlButton?: ReactNode;
}

export function OnScreenControls(props: OnScreenControlsProps) {
    const { status, isSending } = props;
    const live = usePageVisible() && isSending && (!isDriveStatus(status) || status.enabled);
    return <Pad key={String(live)} {...props} live={live} />;
}

function Pad({ status, joints, isSending, fine, layout, turned = 0, buttons, alerts, controlButton, live }: OnScreenControlsProps & { live: boolean }) {
    const { actions, controls } = status;
    const isNarrow = useMedia('(orientation: portrait), (max-width: 560px)');
    const tall = layout ? layout === 'tall' : isNarrow;
    const [showsActions, setShowsActions] = useState(() => localStorage.getItem(ACTIONS_KEY) === 'true');
    const { touches, isLifted, hold } = useTouches(turned);
    const rest = {
        deadman: controls.deadman as number,
        movers: actions.flatMap(({ action, input, joint, along }) => (input === 'button' && (joint || along) ? controls[action] as number ?? [] : [])),
        jaws: jawGoals(controls, actions, joints),
        inverted: [4, 5].filter((axis) => actions.some(({ action, input }) => input === 'axis' && axisOf(controls, action)?.axis === axis && axisOf(controls, action)?.invert)),
    };
    const joy = joyFromTouches(touches, rest);
    const drive = isDriveStatus(status) ? status : null;
    useScreenJoy(live ? { ...joy, isLifted } : null);
    usePanelJoyPublisher(live && drive ? joy : null, joyFromTouches(NO_TOUCH, rest));

    const profile = controllerProfile(status.controller === 'playstation' ? 'playstation' : 'xbox');
    const describe = (inputs: { buttons?: number[]; axes?: number[] }, name?: string) =>
        ({ hint: inputHint(profile, actions, controls, inputs, name), action: showsActions ? actionsOf(actions, controls, inputs) : '' });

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
                pulled={closed ?? Math.abs(joy.axes[axis])}
                finger={closed === undefined ? null : fingerOn(touches, axis, rest.jaws)}
                style={{ gridArea: area }}
            />
        );
    };
    const stick = (area: string, axis: 0 | 2, name: string) => {
        const [x, y] = stickAxes(axis, drive?.controls);
        return (
            <Square area={area}>
                <PadStick
                    {...describe({ axes: [axis, axis + 1] }, name)}
                    handlers={hold({ stick: [x, y] })}
                    held={[...touches.values()].some(({ input }) => 'stick' in input && input.stick.includes(axis))}
                    x={joy.axes[x]}
                    y={joy.axes[y]}
                />
            </Square>
        );
    };
    const unplaced = actions.flatMap(({ action, input }) => (input === 'button' ? controls[action] as number | null ?? [] : []))
        .filter((index) => !PLACED.includes(index));

    const toggleActions = () => {
        localStorage.setItem(ACTIONS_KEY, String(!showsActions));
        setShowsActions(!showsActions);
    };

    const waiting = drive ? 'Take control to drive.' : 'Take control to move the robot.';
    const paused = !isSending || !drive ? ''
        : !drive.enabled ? 'Waiting for the robot to arm the drive.'
            : drive.source === 'car' ? 'The robot follows its own gamepad.' : '';
    const state = !isSending ? waiting
        : !drive ? ''
            : paused || `${commandFromJoy(joy, drive.controls, drive, drive.boosting).speed.toFixed(2)} m/s`;

    const height = layout ? '100%' : tall ? 600 : 'clamp(320px, 56vh, 400px)';

    return (
        <div onContextMenu={(event) => event.preventDefault()} style={{ display: 'grid', gap: 10, height, ...(tall ? TALL : WIDE), ...NO_SELECTION }}>
            <div style={{ gridArea: 'top', display: tall ? 'contents' : 'flex', gap: 10 }}>
                {button(9, { gridArea: 'lb', flex: 1 })}
                <div style={{ gridArea: 'bar', flex: `0 0 ${controlButton ? '352px' : '46%'}`, position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
                    {controlButton ?? <Text aria-label="State" style={{ flex: 1, textAlign: 'center', fontVariantNumeric: 'tabular-nums' }}>{state}</Text>}
                    <Button
                        aria-label="Show the actions"
                        aria-pressed={showsActions}
                        title="Show the actions"
                        type={showsActions ? 'primary' : 'default'}
                        icon={<InfoCircleOutlined />}
                        style={BAR_BUTTON}
                        onClick={toggleActions}
                    />
                    {buttons}
                    <div style={{ position: 'absolute', top: '100%', zIndex: 1 }}>
                        {controlButton && paused && <div className="chamfer-box no-servo-power" role="status">{paused}</div>}
                        {alerts}
                    </div>
                </div>
                {button(10, { gridArea: 'rb', flex: 1 })}
            </div>
            <div style={{ gridArea: 'menu', display: 'flex', gap: 10 }}>
                {[...MENU, ...new Set(unplaced)].map((index) => button(index, { flex: 1 }))}
            </div>
            {trigger('lt', 4)}
            {trigger('rt', 5)}
            {stick('ls', 0, 'Left stick')}
            {stick('rs', 2, 'Right stick')}
            {cluster('dpad', DPAD)}
            {cluster('face', FACE)}
        </div>
    );
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState, type ReactNode } from 'react';
import { Alert, Button, Divider, Radio, Select, Space, Typography } from 'antd';
import {
    AXIS_ACTIONS, BUTTON_ACTIONS, bindAxis, bindButton, isAxisAction, unbindButton,
    type AxisAction, type ButtonAction, type Controls,
} from './bindings.ts';
import { BindingRow } from './BindingRow.tsx';
import { ControllerDrawing } from './ControllerDrawing.tsx';
import { axisName, buttonName, controllerProfile, CONTROLLERS, drawnLayout } from './controllers.ts';
import { DualSensePanel, isDualSenseId, useDualSenseDevice } from './dualsense/index.ts';
import { chooseSource, drivingSource, useChosenSource, type GamepadSource } from './gamepadSource.ts';
import { robotIsHere, setControls, type GamepadStatus } from './gamepadNode.ts';
import { useBindingCapture } from './useBindingCapture.ts';
import { useBrowserGamepad } from './useBrowserGamepad.ts';
import { useCarJoy } from './useCarJoy.ts';
import { VibrationTest } from './VibrationTest.tsx';

const { Text } = Typography;
const SOURCES: Record<GamepadSource, string> = { car: 'Robot (host)', browser: 'Web browser (this device)' };
const ABSENT: Record<GamepadSource, string> = { car: 'no gamepad', browser: 'press a button' };
const FOLLOWED = { car: 'its own gamepad', panel: 'the control panel' };

const PRESSED = 0.5;
const NO_MARKS: Record<'l2' | 'r2', number[]> = { l2: [], r2: [] };

interface Mapping {
    controller: string;
    controls: Controls;
}

interface Notice {
    type: 'info' | 'success' | 'error';
    text: string;
}

const Part = ({ title, width, children }: { title: string; width: string; children: ReactNode }) => (
    <section aria-label={title} style={{ flex: `1 1 ${width}`, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <Divider titlePlacement="left" style={{ margin: 0 }} styles={{ content: { margin: 0 } }}>{title}</Divider>
        {children}
    </section>
);

export function GamepadSettings({ status }: { status: GamepadStatus | null }) {
    const carJoy = useCarJoy(true);
    const [draft, setDraft] = useState<Mapping | null>(null);
    const [layout, setLayout] = useState<string | null>(null);
    const [notice, setNotice] = useState<Notice | null>(null);
    const [saving, setSaving] = useState(false);
    const [marks, setMarks] = useState(NO_MARKS);

    const saved: Mapping | null = status?.controls ? { controller: status.controller, controls: status.controls } : null;
    const mapping = draft ?? saved;
    const seen = useBrowserGamepad();
    const { supported, device } = useDualSenseDevice();
    if (!device && marks !== NO_MARKS) setMarks(NO_MARKS);
    const chosen = useChosenSource();
    const source = drivingSource({ car: carJoy && true, browser: !!seen });
    const robotHere = robotIsHere();
    const drawn = robotHere || source === 'browser' ? seen : null;
    const controllerId = mapping?.controller ?? 'xbox';
    const profile = controllerProfile(layout ?? (drawn?.standard ? drawnLayout(controllerId, drawn.id) : controllerId));
    const joy = source === 'browser' ? seen?.joy ?? null : carJoy || null;
    const showDualSense = device || (seen ? isDualSenseId(seen.id) : supported && (robotHere || !joy));
    const showVibration = seen ? seen.canVibrate : device || (robotHere && carJoy);

    const edit = (controls: Controls, message?: string) => {
        if (!mapping) return;
        setDraft({ controller: mapping.controller, controls });
        setNotice(message ? { type: 'info', text: message } : null);
    };
    const capture = useBindingCapture(joy, source, (action, index) => {
        if (!mapping) return;
        const result = isAxisAction(action)
            ? bindAxis(mapping.controls, action, index)
            : bindButton(mapping.controls, action, index);
        edit(result.controls, result.message);
    });

    const apply = async (next: Mapping | null, controller: string) => {
        setSaving(true);
        const reason = await setControls(controller, next?.controls ?? null);
        setSaving(false);
        if (reason) {
            setNotice({ type: 'error', text: reason });
            return;
        }
        setDraft(null);
        setNotice({ type: 'success', text: next ? 'Saved.' : 'Defaults restored.' });
    };

    if (!mapping) {
        return <Alert type="info" showIcon title="Waiting for the teleop_gamepad node on the robot." />;
    }

    const vibration = showVibration && <VibrationTest ready={!!seen} />;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Space wrap size={[16, 8]}>
                <Radio.Group aria-label="Gamepad" value={source}>
                    {(Object.keys(SOURCES) as GamepadSource[]).map((value) => (
                        <Radio key={value} value={value} onClick={() => chooseSource(value)}>
                            {SOURCES[value]}{value === chosen && !joy && <Text type="warning">, {ABSENT[value]}</Text>}
                        </Radio>
                    ))}
                </Radio.Group>
                {joy && (
                    <Select
                        aria-label="Controller"
                        style={{ width: 240, maxWidth: '100%' }}
                        value={profile.id}
                        onChange={(controller) => {
                            setLayout(controller);
                            setDraft({ controller, controls: mapping.controls });
                        }}
                        options={CONTROLLERS.map(({ id, name }) => ({ value: id, label: name }))}
                    />
                )}
                {joy && status?.source !== undefined && (
                    <Text type="secondary">
                        {status.source ? `The robot follows ${FOLLOWED[status.source]}.` : 'No gamepad input reaches the robot.'}
                    </Text>
                )}
            </Space>
            {showDualSense && <DualSensePanel />}
            {!joy && <Text type="secondary">No gamepad yet: plug it in or pair it, then press a button.</Text>}
            {source === 'browser' && seen && !seen.standard && (
                <Alert type="warning" showIcon title={`${seen.id}: unknown layout, its raw indices are shown and bound.`} />
            )}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 24px' }}>
                {(joy || device) && (
                    <Part title="Input" width="528px">
                        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'center', gap: '8px 16px' }}>
                            {joy && (
                                <div style={{ flex: '1 1 224px', maxWidth: 300 }}>
                                    <ControllerDrawing profile={profile} controls={mapping.controls} joy={joy} marks={device ? [marks.l2, marks.r2] : undefined} />
                                </div>
                            )}
                            {device && <device.Sensors device={device.hid} />}
                        </div>
                    </Part>
                )}
                {(showVibration || device) && (
                    <Part title="Effects" width="584px">
                        {device ? <device.Effects device={device.hid} onMarks={(trigger, next) => setMarks((kept) => ({ ...kept, [trigger]: next }))}>{vibration}</device.Effects> : vibration}
                    </Part>
                )}
                {joy && (
                    <Part title="Controls" width="100%">
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 416px), 1fr))', columnGap: 16 }}>
                            {BUTTON_ACTIONS.map((info) => {
                                const action = info.action as ButtonAction;
                                const button = mapping.controls[action];
                                return (
                                    <BindingRow
                                        key={action}
                                        info={info}
                                        binding={button === null ? null : buttonName(profile, button)}
                                        isPressed={button !== null && !!joy.buttons[button]}
                                        capturing={capture.capturing === action}
                                        onRebind={() => capture.start(action)}
                                        onCancel={capture.cancel}
                                        onClear={action === 'deadman' ? undefined : () => edit(unbindButton(mapping.controls, action))}
                                    />
                                );
                            })}
                            {AXIS_ACTIONS.map((info) => {
                                const action = info.action as AxisAction;
                                const axis = mapping.controls[action];
                                return (
                                    <BindingRow
                                        key={action}
                                        info={info}
                                        binding={axis && axisName(profile, axis.axis)}
                                        isPressed={!!axis && Math.abs(joy.axes[axis.axis] ?? 0) > PRESSED}
                                        capturing={capture.capturing === action}
                                        onRebind={() => capture.start(action)}
                                        onCancel={capture.cancel}
                                        onClear={action === 'reverse' ? () => edit({ ...mapping.controls, reverse: null }) : undefined}
                                        axis={axis}
                                        onAxisChange={(next) => edit({ ...mapping.controls, [action]: next })}
                                    />
                                );
                            })}
                        </div>
                        {notice && <Alert type={notice.type} showIcon title={notice.text} />}
                        <Space wrap style={{ justifyContent: 'flex-end' }}>
                            <Button type="primary" loading={saving} disabled={!draft} onClick={() => apply(mapping, mapping.controller)}>
                                Save
                            </Button>
                            <Button disabled={!draft} onClick={() => { setDraft(null); setLayout(null); setNotice(null); }}>Discard</Button>
                            <Button disabled={saving} onClick={() => apply(null, controllerId)}>Reset to defaults</Button>
                        </Space>
                    </Part>
                )}
            </div>
        </div>
    );
}

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Alert, Button, Radio, Select, Space, Typography } from 'antd';
import { useTopic } from '@panel/hooks/useTopic.ts';
import {
    AXIS_ACTIONS, BUTTON_ACTIONS, bindAxis, bindButton, isAxisAction, unbindButton,
    type Action, type AxisAction, type ButtonAction, type Controls, type JoyState,
} from './bindings.ts';
import { BindingRow } from './BindingRow.tsx';
import { ControllerDrawing } from './ControllerDrawing.tsx';
import { axisName, buttonName, controllerProfile, CONTROLLERS, drawnLayout } from './controllers.ts';
import { DualSensePanel } from './DualSensePanel.tsx';
import { isDualSenseId } from './dualsenseReport.ts';
import { JOY_TOPIC, setControls, type GamepadStatus } from './gamepadNode.ts';
import { useBindingCapture } from './useBindingCapture.ts';
import { useBrowserGamepad, vibrate } from './useBrowserGamepad.ts';

const { Text } = Typography;
const JOY_THROTTLE_MS = 50;
/** game_controller_node repeats its last message, so a silent /joy means an unplugged gamepad. */
const JOY_LOST_MS = 1000;
const SOURCES = { car: 'Plugged into the robot', browser: 'Plugged into this device' };
const FOLLOWED = { car: 'its own gamepad', panel: 'the control panel' };
type Source = keyof typeof SOURCES;

interface Mapping {
    controller: string;
    controls: Controls;
}

interface Notice {
    type: 'info' | 'success' | 'error';
    text: string;
}

export function GamepadSettings({ status }: { status: GamepadStatus | null }) {
    const [carJoy, setCarJoy] = useState<JoyState | null>(null);
    const [chosen, setSource] = useState<Source | null>(null);
    const [draft, setDraft] = useState<Mapping | null>(null);
    const [layout, setLayout] = useState<string | null>(null);
    const [notice, setNotice] = useState<Notice | null>(null);
    const [saving, setSaving] = useState(false);

    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', true, ({ axes, buttons }) => setCarJoy({ axes, buttons }),
        { throttleMs: JOY_THROTTLE_MS });
    useEffect(() => {
        const timer = setTimeout(() => setCarJoy(null), JOY_LOST_MS);
        return () => clearTimeout(timer);
    }, [carJoy]);

    const saved: Mapping | null = status?.controls ? { controller: status.controller, controls: status.controls } : null;
    const mapping = draft ?? saved;
    const seen = useBrowserGamepad();
    const source = chosen ?? (seen ? 'browser' : 'car');
    const browser = source === 'browser' ? seen : null;
    const controllerId = mapping?.controller ?? 'xbox';
    const profile = controllerProfile(layout ?? (browser?.standard ? drawnLayout(controllerId, browser.id) : controllerId));
    const joy = source === 'car' ? carJoy : browser?.joy ?? null;
    const noInput = source === 'car'
        ? 'No gamepad on the robot yet: plug it in, then press a button.'
        : 'No gamepad on this device yet: pair it, then press a button so the browser shows it.';

    const edit = (controls: Controls, message?: string) => {
        if (!mapping) return;
        setDraft({ controller: mapping.controller, controls });
        setNotice(message ? { type: 'info', text: message } : null);
    };
    const capture = useBindingCapture(joy, (action, index) => {
        if (!mapping) return;
        const result = isAxisAction(action)
            ? bindAxis(mapping.controls, action, index)
            : bindButton(mapping.controls, action, index);
        edit(result.controls, result.message);
    });

    const rebind = (action: Action) => {
        setSource(source);
        capture.start(action);
    };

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
        return <Alert type="info" showIcon message="Waiting for the teleop_gamepad node on the robot." />;
    }

    const bindingName = (action: ButtonAction) => {
        const index = mapping.controls[action];
        return index === null ? null : buttonName(profile, index);
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Space wrap size={[16, 8]}>
                <Radio.Group
                    aria-label="Show the gamepad"
                    value={source}
                    onChange={(event) => setSource(event.target.value as Source)}
                    options={Object.entries(SOURCES).map(([value, label]) => ({ value, label }))}
                />
                {joy && (
                    <Select
                        aria-label="Controller"
                        style={{ width: 280, maxWidth: '100%' }}
                        value={profile.id}
                        onChange={(controller) => {
                            setLayout(controller);
                            setDraft({ controller, controls: mapping.controls });
                        }}
                        options={CONTROLLERS.map(({ id, name }) => ({ value: id, label: name }))}
                    />
                )}
                {browser?.canVibrate && <Button onClick={vibrate}>Vibrate</Button>}
            </Space>
            {!joy && <Text type="secondary">{noInput}</Text>}
            {joy && (
                <>
                    {browser && isDualSenseId(browser.id) && <DualSensePanel />}
                    {source === 'car' && seen && isDualSenseId(seen.id) && (
                        <Text type="secondary">{`Touchpad and sensors: choose "${SOURCES.browser}".`}</Text>
                    )}
                    {source === 'browser' && browser && !browser.standard && (
                        <Alert type="warning" showIcon message={`${browser.id}: unknown layout, its raw indices are shown and bound.`} />
                    )}
                    {/* Reversed, so that a narrow screen shows the gamepad above its bindings. */}
                    <div style={{ display: 'flex', flexWrap: 'wrap-reverse', alignItems: 'center', gap: '12px 24px' }}>
                        <div style={{ flex: '1 1 380px', minWidth: 0 }}>
                            {BUTTON_ACTIONS.map((info) => {
                                const action = info.action as ButtonAction;
                                return (
                                    <BindingRow
                                        key={action}
                                        info={info}
                                        binding={bindingName(action)}
                                        capturing={capture.capturing === action}
                                        onRebind={() => rebind(action)}
                                        onCancel={capture.cancel}
                                        onClear={action === 'deadman' ? undefined : () => edit(unbindButton(mapping.controls, action))}
                                    />
                                );
                            })}
                        </div>
                        <div style={{ flex: '1 1 300px', maxWidth: 380, margin: '0 auto', textAlign: 'center' }}>
                            <ControllerDrawing profile={profile} controls={mapping.controls} joy={joy} />
                            <Text type="secondary">
                                {status?.source ? `The robot follows ${FOLLOWED[status.source]}.` : 'No gamepad input reaches the robot.'}
                            </Text>
                        </div>
                    </div>
                    <div>
                        {AXIS_ACTIONS.map((info) => {
                            const action = info.action as AxisAction;
                            const axis = mapping.controls[action];
                            return (
                                <BindingRow
                                    key={action}
                                    info={info}
                                    binding={axis && axisName(profile, axis.axis)}
                                    capturing={capture.capturing === action}
                                    onRebind={() => rebind(action)}
                                    onCancel={capture.cancel}
                                    onClear={action === 'reverse' ? () => edit({ ...mapping.controls, reverse: null }) : undefined}
                                    axis={axis}
                                    onAxisChange={(next) => edit({ ...mapping.controls, [action]: next })}
                                />
                            );
                        })}
                    </div>
                    {notice && <Alert type={notice.type} showIcon message={notice.text} />}
                    <Space wrap style={{ justifyContent: 'flex-end' }}>
                        <Button type="primary" loading={saving} disabled={!draft} onClick={() => apply(mapping, mapping.controller)}>
                            Save
                        </Button>
                        <Button disabled={!draft} onClick={() => { setDraft(null); setLayout(null); setNotice(null); }}>Discard</Button>
                        <Button disabled={saving} onClick={() => apply(null, controllerId)}>Reset to defaults</Button>
                    </Space>
                </>
            )}
        </div>
    );
}

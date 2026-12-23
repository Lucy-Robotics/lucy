/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Alert, Button, Card, Divider, Radio, Space, Typography, theme } from 'antd';
import { useTopic } from '@panel/hooks/useTopic.ts';
import {
    AXIS_ACTIONS, BUTTON_ACTIONS, bindAxis, bindButton, isAxisAction, unbindButton,
    type AxisAction, type ButtonAction, type Controls, type JoyState,
} from './bindings.ts';
import { BindingRow } from './BindingRow.tsx';
import { ControllerDrawing } from './ControllerDrawing.tsx';
import { axisName, buttonName, controllerProfile, CONTROLLERS } from './controllers.ts';
import { JOY_TOPIC, setControls, STATUS_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { useBindingCapture } from './useBindingCapture.ts';
import { useBrowserGamepad } from './useBrowserGamepad.ts';

const { Title, Text } = Typography;
const JOY_THROTTLE_MS = 50;
/** joy_node repeats its last message, so a silent /joy means an unplugged gamepad. */
const JOY_LOST_MS = 1000;
const SOURCES = { car: 'Plugged into the robot', browser: 'Plugged into this device' };
const FOLLOWED = { car: 'the gamepad plugged into it', panel: 'the control panel' };
type Source = keyof typeof SOURCES;

interface Mapping {
    controller: string;
    controls: Controls;
}

interface Notice {
    type: 'info' | 'success' | 'error';
    text: string;
}

export default function GamepadPage() {
    const { token } = theme.useToken();
    const [status, setStatus] = useState<GamepadStatus | null>(null);
    const [carJoy, setCarJoy] = useState<JoyState | null>(null);
    const [source, setSource] = useState<Source>('car');
    const [draft, setDraft] = useState<Mapping | null>(null);
    const [notice, setNotice] = useState<Notice | null>(null);
    const [saving, setSaving] = useState(false);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setStatus(JSON.parse(msg.data) as GamepadStatus);
        } catch {
            setStatus(null);
        }
    }, { latched: true });
    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', true, ({ axes, buttons }) => setCarJoy({ axes, buttons }),
        { throttleMs: JOY_THROTTLE_MS });
    useEffect(() => {
        const timer = setTimeout(() => setCarJoy(null), JOY_LOST_MS);
        return () => clearTimeout(timer);
    }, [carJoy]);

    const saved: Mapping | null = status?.controls ? { controller: status.controller, controls: status.controls } : null;
    const mapping = draft ?? saved;
    const profile = controllerProfile(mapping?.controller ?? 'xbox');
    const browser = useBrowserGamepad(profile.id, source === 'browser');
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
        return (
            <div style={{ padding: 16 }}>
                <Alert type="info" showIcon message="Waiting for the teleop_gamepad node on the robot." />
            </div>
        );
    }

    const bindingName = (action: ButtonAction) => {
        const index = mapping.controls[action];
        return index === null ? null : buttonName(profile, index);
    };

    return (
        <div style={{ height: '100%', overflowY: 'auto', padding: 16, boxSizing: 'border-box' }}>
            <Title level={4}>Gamepad</Title>
            <Space wrap style={{ marginBottom: 8 }}>
                <Text>Show the gamepad:</Text>
                <Radio.Group
                    aria-label="Show the gamepad"
                    value={source}
                    onChange={(event) => setSource(event.target.value as Source)}
                    options={Object.entries(SOURCES).map(([value, label]) => ({ value, label }))}
                />
            </Space>
            {!joy && <div><Text type="secondary">{noInput}</Text></div>}
            {joy && (
                <>
                    <Divider orientation="left">Controller</Divider>
                    <div role="radiogroup" aria-label="Controller" style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
                        {CONTROLLERS.map((option) => {
                            const selected = option.id === profile.id;
                            return (
                                <Card
                                    key={option.id}
                                    size="small"
                                    hoverable
                                    role="radio"
                                    aria-checked={selected}
                                    onClick={() => setDraft({ controller: option.id, controls: mapping.controls })}
                                    style={{ width: 200, borderColor: selected ? token.colorPrimary : undefined }}
                                >
                                    <ControllerDrawing profile={option} />
                                    <Text strong={selected}>{option.name}</Text>
                                </Card>
                            );
                        })}
                    </div>

                    <Divider orientation="left">Live</Divider>
                    <div>
                        <Text type="secondary">
                            {status?.source ? `The robot follows ${FOLLOWED[status.source]}.` : 'No gamepad input reaches the robot.'}
                        </Text>
                    </div>
                    {source === 'browser' && browser && !browser.standard && (
                        <Alert type="warning" showIcon message={`${browser.id}: unknown layout, its raw indices are shown and bound.`} />
                    )}
                    <div style={{ maxWidth: 420 }}>
                        <ControllerDrawing profile={profile} joy={joy} />
                    </div>

                    <Divider orientation="left">Bindings</Divider>
                    <Text type="secondary">Editing never moves the robot. After saving, release the deadman before driving again.</Text>
                    {notice && <Alert type={notice.type} showIcon message={notice.text} style={{ marginBottom: 12 }} />}
                    {BUTTON_ACTIONS.map((info) => {
                        const action = info.action as ButtonAction;
                        return (
                            <BindingRow
                                key={action}
                                info={info}
                                binding={bindingName(action)}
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
                                capturing={capture.capturing === action}
                                onRebind={() => capture.start(action)}
                                onCancel={capture.cancel}
                                onClear={action === 'reverse' ? () => edit({ ...mapping.controls, reverse: null }) : undefined}
                                axis={axis}
                                onAxisChange={(next) => edit({ ...mapping.controls, [action]: next })}
                            />
                        );
                    })}

                    <Space style={{ marginTop: 16 }}>
                        <Button type="primary" loading={saving} disabled={!draft} onClick={() => apply(mapping, mapping.controller)}>
                            Save
                        </Button>
                        <Button disabled={!draft} onClick={() => { setDraft(null); setNotice(null); }}>Discard</Button>
                        <Button disabled={saving} onClick={() => apply(null, profile.id)}>Reset to defaults</Button>
                    </Space>
                </>
            )}
        </div>
    );
}

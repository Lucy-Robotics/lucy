/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Alert, Button, Radio, Select, Space, Typography } from 'antd';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { axisOf, bindAxis, bindButton, type ActionInfo, type Controls, type JoyState } from './bindings.ts';
import { BindingRow } from './BindingRow.tsx';
import { ControllerDrawing } from './ControllerDrawing.tsx';
import { axisName, buttonName, controllerProfile, CONTROLLERS, recognisedController } from './controllers.ts';
import { JOY_TOPIC, setControls, type GamepadStatus } from './gamepadNode.ts';
import { useBindingCapture } from './useBindingCapture.ts';
import { useBrowserGamepad } from './useBrowserGamepad.ts';

const { Text } = Typography;
const JOY_THROTTLE_MS = 50;
/** game_controller_node repeats its last message, so a silent /joy means an unplugged gamepad. */
const JOY_LOST_MS = 1000;
const PICKS_KEY = 'gamepad_controllers';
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
    const [chosenSource, setChosenSource] = useState<Source | null>(null);
    const [picks, setPicks] = useState<Record<string, string>>(() => JSON.parse(localStorage.getItem(PICKS_KEY) ?? '{}'));
    const [draft, setDraft] = useState<Mapping | null>(null);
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
    const connected = useBrowserGamepad();
    const source = chosenSource ?? (connected ? 'browser' : 'car');
    const browser = source === 'browser' ? connected : null;
    const savedController = mapping?.controller ?? 'xbox';
    const profile = controllerProfile(browser ? picks[browser.id] ?? recognisedController(browser, savedController) : savedController);
    const joy = source === 'car' ? carJoy : browser?.joy ?? null;
    const noInput = source === 'car'
        ? 'No gamepad on the robot yet: plug it in, then press a button.'
        : 'No gamepad on this device yet: pair it, then press a button so the browser shows it.';

    const edit = (controls: Controls, message?: string) => {
        if (!mapping) return;
        setDraft({ controller: mapping.controller, controls });
        setNotice(message ? { type: 'info', text: message } : null);
    };
    const actions = status?.actions ?? [];
    const capture = useBindingCapture(joy, ({ action, input }, index) => {
        if (!mapping) return;
        const result = (input === 'axis' ? bindAxis : bindButton)(mapping.controls, actions, action, index);
        edit(result.controls, result.message);
    });

    const pickController = (controller: string) => {
        if (!browser) {
            setDraft({ controller, controls: mapping!.controls });
            return;
        }
        const next = { ...picks, [browser.id]: controller };
        localStorage.setItem(PICKS_KEY, JSON.stringify(next));
        setPicks(next);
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

    const row = (info: ActionInfo, binding: string | null) => ({
        info,
        binding,
        capturing: capture.capturing?.action === info.action,
        onRebind: () => capture.start(info),
        onCancel: capture.cancel,
        onClear: info.required ? undefined : () => edit({ ...mapping.controls, [info.action]: null }),
    });

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Space wrap size={[16, 8]}>
                <Radio.Group
                    aria-label="Show the gamepad"
                    value={source}
                    onChange={(event) => setChosenSource(event.target.value as Source)}
                    options={Object.entries(SOURCES).map(([value, label]) => ({ value, label }))}
                />
                {joy && (
                    <Select
                        aria-label="Controller"
                        style={{ width: 280, maxWidth: '100%' }}
                        value={profile.id}
                        onChange={pickController}
                        options={CONTROLLERS.map(({ id, name }) => ({ value: id, label: name }))}
                    />
                )}
            </Space>
            {!joy && <Text type="secondary">{noInput}</Text>}
            {joy && (
                <>
                    {browser && !browser.standard && (
                        <Alert type="warning" showIcon message={`${browser.id}: unknown layout, its raw indices are shown and bound.`} />
                    )}
                    {/* Reversed, so that a narrow screen shows the gamepad above its bindings. */}
                    <div style={{ display: 'flex', flexWrap: 'wrap-reverse', alignItems: 'center', gap: '12px 24px' }}>
                        <div style={{ flex: '1 1 380px', minWidth: 0 }}>
                            {actions.filter(({ input }) => input === 'button').map((info) => {
                                const button = mapping.controls[info.action] as number | null;
                                return <BindingRow key={info.action} {...row(info, button === null ? null : buttonName(profile, button))} />;
                            })}
                        </div>
                        <div style={{ flex: '1 1 300px', maxWidth: 380, margin: '0 auto', textAlign: 'center' }}>
                            <ControllerDrawing profile={profile} actions={actions} controls={mapping.controls} joy={joy} />
                            {status?.source !== undefined && (
                                <Text type="secondary">
                                    {status.source ? `The robot follows ${FOLLOWED[status.source]}.` : 'No gamepad input reaches the robot.'}
                                </Text>
                            )}
                        </div>
                    </div>
                    <div>
                        {actions.filter(({ input }) => input === 'axis').map((info) => {
                            const axis = axisOf(mapping.controls, info.action);
                            return (
                                <BindingRow
                                    key={info.action}
                                    {...row(info, axis && axisName(profile, axis.axis))}
                                    axis={axis}
                                    onAxisChange={(next) => edit({ ...mapping.controls, [info.action]: next })}
                                />
                            );
                        })}
                    </div>
                    {notice && <Alert type={notice.type} showIcon message={notice.text} />}
                    <Space wrap style={{ justifyContent: 'flex-end' }}>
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

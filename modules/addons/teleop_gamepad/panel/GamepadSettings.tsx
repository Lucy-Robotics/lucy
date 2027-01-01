/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Alert, Button, Radio, Select, Space, Typography } from 'antd';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { ArmSpeed } from './ArmSpeed.tsx';
import { axisOf, bindAxis, bindButton, type ActionInfo, type Controls, type JoyState } from './bindings.ts';
import { BindingRow } from './BindingRow.tsx';
import { ControllerDrawing } from './ControllerDrawing.tsx';
import { axisName, buttonName, controllerProfile, CONTROLLERS, drawnLayout } from './controllers.ts';
import { DualSensePanel } from './DualSensePanel.tsx';
import { useDualSenseDevice } from './dualSenseDevice.ts';
import { isDualSenseId } from './dualsenseReport.ts';
import { isDriveStatus, JOY_TOPIC, robotIsHere, setControls, type GamepadStatus } from './gamepadNode.ts';
import { OnScreenGamepad } from './OnScreenGamepad.tsx';
import { useBindingCapture } from './useBindingCapture.ts';
import { useBrowserGamepad, vibrate } from './useBrowserGamepad.ts';

const { Text } = Typography;
const JOY_THROTTLE_MS = 50;
/** game_controller_node repeats its last message, so a silent /joy means an unplugged gamepad. */
const JOY_LOST_MS = 1000;
const SOURCES = { car: 'Plugged into the robot', browser: 'Plugged into this device', screen: 'On-screen gamepad' };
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

export function GamepadSettings({ status, fine, isSending }: { status: GamepadStatus | null; fine: boolean; isSending: boolean }) {
    const [carJoy, setCarJoy] = useState<JoyState | null>(null);
    const [source, setSource] = useState<Source | null>(null);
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
    const { supported, device } = useDualSenseDevice();
    const sending = seen ? 'browser' : carJoy ? 'car' : null;
    if (!source && sending) setSource(sending);
    const oneGamepad = robotIsHere();
    const onScreen = source === 'screen' && isDriveStatus(status);
    const options = Object.entries(SOURCES)
        .filter(([value]) => (value === 'car' ? !oneGamepad : value !== 'screen' || isDriveStatus(status)))
        .map(([value, label]) => ({ value, label }));
    const browser = oneGamepad || source === 'browser' ? seen : null;
    const controllerId = mapping?.controller ?? 'xbox';
    const profile = controllerProfile(layout ?? (browser?.standard ? drawnLayout(controllerId, browser.id) : controllerId));
    const joy = onScreen ? null : (oneGamepad || source !== 'browser' ? carJoy : null) ?? browser?.joy ?? null;
    const showDualSense = !onScreen && (device || (seen ? isDualSenseId(seen.id) : supported && (oneGamepad || !joy)));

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
        isOn: fine && info.action === 'fine',
        capturing: capture.capturing?.action === info.action,
        onRebind: () => capture.start(info),
        onCancel: capture.cancel,
        onClear: info.required ? undefined : () => edit({ ...mapping.controls, [info.action]: null }),
    });

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Space wrap size={[16, 8]}>
                {options.length > 1 && (
                    <Radio.Group
                        aria-label="Show the gamepad"
                        value={onScreen ? 'screen' : oneGamepad ? 'browser' : source ?? 'car'}
                        onChange={(event) => setSource(event.target.value as Source)}
                        options={options}
                    />
                )}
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
                {!onScreen && seen?.canVibrate && <Button onClick={vibrate}>Vibrate</Button>}
            </Space>
            {showDualSense && <DualSensePanel />}
            {onScreen && <OnScreenGamepad status={status} isSending={isSending} onClose={() => setSource('car')} />}
            {!onScreen && !joy && <Text type="secondary">No gamepad yet: plug it in or pair it, then press a button.</Text>}
            {joy && (
                <>
                    {browser?.joy === joy && !browser.standard && (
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
                        {status && actions.some(({ joint, along }) => joint || along) && <ArmSpeed status={status} />}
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
                        <Button disabled={!draft} onClick={() => { setDraft(null); setLayout(null); setNotice(null); }}>Discard</Button>
                        <Button disabled={saving} onClick={() => apply(null, controllerId)}>Reset to defaults</Button>
                    </Space>
                </>
            )}
        </div>
    );
}

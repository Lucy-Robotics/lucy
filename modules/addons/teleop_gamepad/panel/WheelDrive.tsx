/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Alert, Button, Card, Slider, Switch, Typography } from 'antd';
import type { RobotComponentProps } from '@panel/features/panelModules.ts';
import { CONTROL_OFF_HINT, ReadOnlyHint } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { useTopic } from '@panel/hooks/useTopic.ts';
import type { Rgb } from './dualsenseReport.ts';
import { useDualSense } from './useDualSense.ts';
import { buttonName, controllerProfile } from './controllers.ts';
import { DrivePad } from './DrivePad.tsx';
import { DriveReading } from './DriveReading.tsx';
import { setGamepadEnabled, setSpeedScale, STATUS_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { usePanelDrive } from './usePanelDrive.ts';
import { useWheelReadouts } from './useWheelReadouts.ts';
import { degrees } from './wheelDriveReadout.ts';

const { Text } = Typography;
const SOURCE_NAMES = { car: 'Gamepad on the car', panel: 'This panel' };
const SPEED_STEP = 0.1;
const IN_CONTROL: Rgb = [0, 255, 0];
const NOT_IN_CONTROL: Rgb = [0, 0, 255];

function SwitchRow({ label, reason, ...props }: {
    label: string; reason?: string; checked: boolean; disabled: boolean; onChange: (on: boolean) => void;
}) {
    return (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Text>{label}</Text>
            <ReadOnlyHint reason={reason}>
                <Switch aria-label={label} {...props} />
            </ReadOnlyHint>
        </div>
    );
}

export function WheelDrive({ params, page: { isSending } }: RobotComponentProps) {
    const [status, setStatus] = useState<GamepadStatus | null>(null);
    const [draftSpeed, setDraftSpeed] = useState<number | null>(null);
    const [keyboardOn, setKeyboardOn] = useState(false);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            const next = JSON.parse(msg.data) as GamepadStatus;
            setStatus(next);
            // An answer to an earlier step must not pull the slider back.
            setDraftSpeed((draft) =>
                draft !== null && Math.abs(next.max_speed * next.speed_scale - draft) < SPEED_STEP / 2 ? null : draft);
        } catch {
            setStatus(null);
        }
    }, { latched: true });
    const { speed, battery, angle } = useWheelReadouts(params);
    const allowed = isSending && !!status?.enabled;
    const { pad, setPad, shown, driving, gamepad, command } = usePanelDrive(status, allowed, keyboardOn);
    // R2 pushes back while boost is held, so the driver feels it.
    const boostHeld = allowed && !!status?.boosting && !!gamepad?.joy.buttons[status.controls.boost ?? -1];
    const dualSense = useDualSense(isSending ? IN_CONTROL : NOT_IN_CONTROL, boostHeld);

    // Releasing control or leaving the page turns drive off; another client's session is left alone.
    useEffect(() => {
        if (!isSending) return;
        return () => setGamepadEnabled(false);
    }, [isSending]);

    const topSpeed = status?.max_speed ?? 1;
    const maxSpeed = topSpeed * (status?.speed_scale ?? 1);
    const reason = isSending ? undefined : CONTROL_OFF_HINT;
    const deadman = status?.controls
        ? `${buttonName(controllerProfile(status.controller), status.controls.deadman)} ${status.deadman ? 'held' : 'released'}`
        : '-';

    return (
        <Card size="small" title="Wheel drive">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <SwitchRow
                    label="Drive"
                    reason={reason}
                    checked={!!status?.enabled}
                    disabled={!isSending || !status}
                    onChange={setGamepadEnabled}
                />
                <SwitchRow
                    label="Keyboard drive"
                    reason={reason}
                    checked={keyboardOn}
                    disabled={!allowed}
                    onChange={setKeyboardOn}
                />
                <Text>Max speed {status ? `${maxSpeed.toFixed(1)} m/s` : '-'}</Text>
                <ReadOnlyHint reason={reason} block>
                    <Slider
                        aria-label="Max speed"
                        min={0}
                        max={topSpeed}
                        step={SPEED_STEP}
                        value={draftSpeed ?? maxSpeed}
                        disabled={!isSending || !status}
                        onChange={setDraftSpeed}
                        onChangeComplete={(value) => setSpeedScale(value / topSpeed, () => setDraftSpeed(null))}
                    />
                </ReadOnlyHint>
                <ReadOnlyHint reason={reason} block>
                    <DrivePad disabled={!allowed} value={pad} shown={shown} driving={driving} onChange={setPad} />
                </ReadOnlyHint>
                <Text type="secondary" style={{ textAlign: 'center' }}>
                    {allowed
                        ? 'Drag the pad, or hold W A S D or the arrows with Keyboard drive on. Space stops.'
                        : 'Switch Drive on to drive from here.'}
                </Text>
                {command && (
                    <Text style={{ textAlign: 'center' }} aria-label="Command">
                        {status?.boosting ? 'Boost' : 'Command'} {command.speed.toFixed(2)} m/s, {degrees(command.steering)}
                    </Text>
                )}
                {gamepad && !gamepad.standard && (
                    <Alert
                        type="warning"
                        showIcon
                        message={`${gamepad.id}: unknown layout, its raw buttons are used. Check the bindings on the GAMEPAD page.`}
                    />
                )}
                <DriveReading label="Speed" value={speed === null ? '-' : `${speed.toFixed(2)} m/s`} />
                <DriveReading label="Steering" value={angle === null ? '-' : degrees(angle)} />
                <DriveReading
                    label="Battery"
                    value={battery === null ? '-' : `${battery.voltage.toFixed(1)} V, ${Math.round(battery.percentage * 100)} %`}
                />
                <DriveReading label="Computer gamepad" value={gamepad ? gamepad.id : 'none, press a button to wake it'} />
                {dualSense.supported && !dualSense.connected && (
                    <Button size="small" onClick={dualSense.connect}>Connect the DualSense light and R2 feedback</Button>
                )}
                <DriveReading label="Following" value={status?.source ? SOURCE_NAMES[status.source] : '-'} />
                <DriveReading label="Deadman" value={deadman} />
            </div>
        </Card>
    );
}

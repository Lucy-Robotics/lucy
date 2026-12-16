/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Card, Slider, Switch, Typography } from 'antd';
import type { RobotComponentProps } from '@panel/features/panelModules.ts';
import { CONTROL_OFF_HINT, ReadOnlyHint } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { buttonName, controllerProfile } from './controllers.ts';
import { setGamepadEnabled, setSpeedScale, STATUS_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { batteryPercent, numberParam, steeringAngle, stringParam } from './wheelDriveReadout.ts';

const { Text } = Typography;

function Reading({ label, value }: { label: string; value: string }) {
    return (
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <Text type="secondary">{label}</Text>
            <Text>{value}</Text>
        </div>
    );
}

export function WheelDrive({ params, page: { isSending } }: RobotComponentProps) {
    const [status, setStatus] = useState<GamepadStatus | null>(null);
    const [speed, setSpeed] = useState<number | null>(null);
    const [servo, setServo] = useState<number | null>(null);
    const [volts, setVolts] = useState<number | null>(null);
    const [scalePercent, setScalePercent] = useState<number | null>(null);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setStatus(JSON.parse(msg.data) as GamepadStatus);
            setScalePercent(null);
        } catch {
            setStatus(null);
        }
    }, true);
    useTopic<{ twist: { twist: { linear: { x: number } } } }>(
        stringParam(params, 'odom_topic', '/odom'), 'nav_msgs/msg/Odometry', true,
        (msg) => setSpeed(msg.twist.twist.linear.x),
    );
    useTopic<{ data: number }>(
        stringParam(params, 'steering_topic', '/sensors/servo_position_command'), 'std_msgs/msg/Float64', true,
        (msg) => setServo(msg.data),
    );
    useTopic<{ state: { voltage_input: number } }>(
        stringParam(params, 'state_topic', '/sensors/core'), 'vesc_msgs/msg/VescStateStamped', true,
        (msg) => setVolts(msg.state.voltage_input),
    );

    // Releasing control or leaving the page turns the gamepad off; another client's session is left alone.
    useEffect(() => {
        if (!isSending) return;
        return () => setGamepadEnabled(false);
    }, [isSending]);

    const cells = numberParam(params, 'battery_cells', 3);
    const angle = servo === null
        ? null
        : steeringAngle(servo, numberParam(params, 'servo_gain', -0.88), numberParam(params, 'servo_offset', 0.5));
    const percent = scalePercent ?? Math.round((status?.speed_scale ?? 1) * 100);
    const maxSpeed = status ? `${((status.max_speed * percent) / 100).toFixed(2)} m/s` : '-';
    const reason = isSending ? undefined : CONTROL_OFF_HINT;
    const deadman = status?.controls
        ? `${buttonName(controllerProfile(status.controller), status.controls.deadman)} ${status.deadman ? 'held' : 'released'}`
        : '-';

    return (
        <Card size="small" title="Wheel drive">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <Text>Gamepad</Text>
                    <ReadOnlyHint reason={reason}>
                        <Switch
                            aria-label="Gamepad drive"
                            checked={!!status?.enabled}
                            disabled={!isSending || !status}
                            onChange={setGamepadEnabled}
                        />
                    </ReadOnlyHint>
                </div>
                <Text>Max speed {percent} % ({maxSpeed})</Text>
                <ReadOnlyHint reason={reason} block>
                    <Slider
                        aria-label="Max speed"
                        min={0}
                        max={100}
                        value={percent}
                        disabled={!isSending || !status}
                        onChange={setScalePercent}
                        onChangeComplete={(value) => setSpeedScale(value / 100)}
                    />
                </ReadOnlyHint>
                <Reading label="Speed" value={speed === null ? '-' : `${speed.toFixed(2)} m/s`} />
                <Reading label="Steering" value={angle === null ? '-' : `${((angle * 180) / Math.PI).toFixed(1)}°`} />
                <Reading
                    label="Battery"
                    value={volts === null ? '-' : `${volts.toFixed(1)} V, ${batteryPercent(volts, cells)} %`}
                />
                <Reading label="Deadman" value={deadman} />
            </div>
        </Card>
    );
}

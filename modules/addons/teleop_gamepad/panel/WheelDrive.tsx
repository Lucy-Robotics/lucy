/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type CSSProperties } from 'react';
import { Alert, Card, Slider, Typography } from 'antd';
import type { RobotComponentProps } from '@panel/features/panelModules.ts';
import { ReadOnlyHint } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { UI_WARNING } from '@panel/Constants/uiTheme.ts';
import { DrivePad } from './DrivePad.tsx';
import { GamepadStatusIcon } from './GamepadStatusIcon.tsx';
import { setSpeedScale, type DriveStatus } from './gamepadNode.ts';
import { useGamepadStatus } from './useGamepadStatus.ts';
import { usePanelDrive } from './usePanelDrive.ts';
import { degrees } from './wheelDriveReadout.ts';

const { Text } = Typography;
const SPEED_STEP = 0.1;
export const TAKE_CONTROL_TOOLTIP = 'Read-only: Take control to drive.';
const IDLE_COMMAND = { speed: 0, steering: 0 };
const SLOT: CSSProperties = { display: 'block', minHeight: 22, textAlign: 'center' };
const FIGURE: CSSProperties = { display: 'inline-block', textAlign: 'right', fontVariantNumeric: 'tabular-nums' };

export function WheelDrive({ page: { isSending } }: RobotComponentProps) {
    const status = useGamepadStatus() as DriveStatus | null;
    const [draftSpeed, setDraftSpeed] = useState<number | null>(null);

    useEffect(() => {
        if (!status) return;
        // An answer to an earlier step must not pull the slider back.
        setDraftSpeed((draft) =>
            draft !== null && Math.abs(status.max_speed * status.speed_scale - draft) < SPEED_STEP / 2 ? null : draft);
    }, [status]);
    const allowed = isSending && !!status?.enabled;
    const { pad, setPad, shown, driving, gamepad, unused, command, held, tried } = usePanelDrive(status, allowed);
    // R2 pushes back while boost is held, so the driver feels it.
    const boostHeld = allowed && !!status?.boosting && !!gamepad?.joy.buttons[status.controls.boost ?? -1];

    const topSpeed = status?.max_speed ?? 1;
    const maxSpeed = topSpeed * (status?.speed_scale ?? 1);
    const shownCommand = command ?? IDLE_COMMAND;
    const reason = isSending ? undefined : TAKE_CONTROL_TOOLTIP;

    return (
        <Card
            size="small"
            title="Wheel drive"
            extra={<GamepadStatusIcon gamepad={gamepad?.id ?? null} unused={unused} boostHeld={boostHeld} />}
        >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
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
                    <DrivePad disabled={!allowed} value={pad} shown={shown} driving={driving} held={held} onChange={setPad} />
                </ReadOnlyHint>
                {allowed ? (
                    <Text type={driving ? undefined : 'secondary'} style={SLOT} aria-label="Command">
                        <span style={{ ...FIGURE, minWidth: '7ch' }}>{status?.boosting ? 'Boost' : 'Command'}</span>
                        {' '}<span style={{ ...FIGURE, minWidth: '5ch' }}>{shownCommand.speed.toFixed(2)}</span>
                        {' m/s, '}<span style={{ ...FIGURE, minWidth: '6ch' }}>{degrees(shownCommand.steering)}</span>
                    </Text>
                ) : (
                    <Text
                        type={!isSending && tried ? undefined : 'secondary'}
                        style={{ ...SLOT, color: !isSending && tried ? UI_WARNING : undefined }}
                    >
                        {isSending ? 'Waiting for the robot to arm the drive.' : 'Take control to drive.'}
                    </Text>
                )}
                {gamepad && !unused && !gamepad.standard && (
                    <Alert
                        type="warning"
                        showIcon
                        title={`${gamepad.id}: unknown layout, its raw buttons are used. Check the bindings in GAMEPAD.`}
                    />
                )}
            </div>
        </Card>
    );
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useState } from 'react';
import { Button, Select, Typography, message } from 'antd';
import type { PluggedArm } from './calibrationModel.ts';
import { portChoices, type ArmRole } from './armCards.ts';
import { armColor } from '../../../Utils/armIdentity.ts';
import { FindFollowerModal } from './FindFollowerModal.tsx';

const { Text } = Typography;

const ASSIGN_COMMAND: Record<ArmRole, string> = { follower: 'select_adapter', leader: 'assign_leader' };

const Swatch: React.FC<{ serial: string }> = ({ serial }) => {
    const color = armColor(serial);
    if (!color) return null;
    return (
        <span
            data-arm-color={color}
            style={{ display: 'inline-block', width: 10, height: 10, marginRight: 6, verticalAlign: 'middle', background: color, border: '1px solid var(--color-border)' }}
        />
    );
};

export const ArmPortRow: React.FC<{
    role: ArmRole;
    arms: PluggedArm[];
    busy: boolean;
    onAssign: (command: string, serial: string) => Promise<boolean>;
}> = ({ role, arms, busy, onAssign }) => {
    const [finding, setFinding] = useState(false);
    const current = arms.find((arm) => arm.role === role)?.serial;
    return (
        <div data-testid={`${role}-port`} style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '12px 0' }}>
            <Text style={{ flex: 'none' }}>Port</Text>
            <Select
                showSearch
                style={{ flex: 1, minWidth: 0 }}
                placeholder="Choose a port"
                value={current}
                disabled={busy}
                optionFilterProp="search"
                options={portChoices(arms, role).map((arm) => ({
                    value: arm.serial,
                    search: `${arm.port} ${arm.serial}`,
                    label: (
                        <>
                            <Swatch serial={arm.serial} />
                            {arm.port} · {arm.serial}
                        </>
                    ),
                }))}
                onChange={async (serial: string) => {
                    if (await onAssign(ASSIGN_COMMAND[role], serial)) {
                        message.success({ content: `Saved as the ${role} port`, key: 'arm-port' });
                    }
                }}
            />
            <Button disabled={busy} onClick={() => setFinding(true)}>Find port</Button>
            <FindFollowerModal role={role} open={finding} onClose={() => setFinding(false)} />
        </div>
    );
};

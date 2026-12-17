/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useState } from 'react';
import { Button, Select, Typography } from 'antd';
import type { PluggedArm } from './calibrationModel.ts';
import { portChoices, type ArmRole } from './armCards.ts';
import { armColor } from './armColor.ts';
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

const PortRow: React.FC<{
    role: ArmRole;
    arms: PluggedArm[];
    busy: boolean;
    onAssign: (command: string, serial: string) => void;
}> = ({ role, arms, busy, onAssign }) => {
    const [finding, setFinding] = useState(false);
    const current = arms.find((arm) => arm.role === role)?.serial;
    return (
        <div data-testid={`${role}-port`} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <Text style={{ width: 96, flex: 'none' }}>{role === 'leader' ? 'Leader port' : 'Follower port'}</Text>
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
                onChange={(serial: string) => onAssign(ASSIGN_COMMAND[role], serial)}
            />
            <Button disabled={busy} onClick={() => setFinding(true)}>Find port</Button>
            <FindFollowerModal role={role} open={finding} onClose={() => setFinding(false)} />
        </div>
    );
};

export const ArmPortRows: React.FC<{
    arms: PluggedArm[];
    busy: boolean;
    onAssign: (command: string, serial: string) => void;
}> = (props) => (
    <div style={{ margin: '12px 0' }}>
        <PortRow role="follower" {...props} />
        <PortRow role="leader" {...props} />
    </div>
);

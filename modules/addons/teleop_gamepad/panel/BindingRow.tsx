/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Slider, Space, Switch, Tag, Typography } from 'antd';
import { isAxisAction, type ActionInfo, type AxisBinding } from './bindings.ts';

const { Text } = Typography;

interface BindingRowProps {
    info: ActionInfo;
    binding: string | null;
    capturing: boolean;
    onRebind: () => void;
    onCancel: () => void;
    /** Missing for an action that must stay bound. */
    onClear?: () => void;
    axis?: AxisBinding | null;
    onAxisChange?: (axis: AxisBinding) => void;
}

export function BindingRow({ info, binding, capturing, onRebind, onCancel, onClear, axis, onAxisChange }: BindingRowProps) {
    return (
        <div
            data-action={info.action}
            style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '8px 0' }}
        >
            <div style={{ flex: '1 1 180px', minWidth: 0 }}>
                <Text strong>{info.label}</Text>
                <br />
                <Text type="secondary">{info.hint}</Text>
            </div>
            <Tag color={capturing ? 'processing' : binding ? 'default' : undefined} style={{ minWidth: 110 }}>
                {capturing ? (isAxisAction(info.action) ? 'Move an axis...' : 'Press a button...') : binding ?? 'Unbound'}
            </Tag>
            <Space>
                {capturing
                    ? <Button size="small" onClick={onCancel}>Cancel</Button>
                    : <Button size="small" aria-label={`Rebind ${info.label}`} onClick={onRebind}>Rebind</Button>}
                {(onClear || !isAxisAction(info.action)) && (
                    <Button
                        size="small"
                        aria-label={`Clear ${info.label}`}
                        disabled={!onClear || binding === null}
                        onClick={onClear}
                    >
                        Clear
                    </Button>
                )}
            </Space>
            {axis && onAxisChange && (
                <Space style={{ flex: '1 1 260px' }}>
                    <Switch
                        size="small"
                        aria-label={`Invert ${info.label}`}
                        checked={axis.invert}
                        onChange={(invert) => onAxisChange({ ...axis, invert })}
                    />
                    <Text>Invert</Text>
                    <Text type="secondary">Deadzone {Math.round(axis.deadzone * 100)} %</Text>
                    <Slider
                        aria-label={`${info.label} deadzone`}
                        style={{ width: 120 }}
                        min={0}
                        max={50}
                        value={Math.round(axis.deadzone * 100)}
                        onChange={(percent) => onAxisChange({ ...axis, deadzone: percent / 100 })}
                    />
                </Space>
            )}
        </div>
    );
}

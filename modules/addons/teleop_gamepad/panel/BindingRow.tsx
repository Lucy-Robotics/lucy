/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Slider, Space, Switch, Tag, Tooltip, Typography } from 'antd';
import { TOOLTIP_Z_INDEX } from './tooltip.ts';
import type { ActionInfo, AxisBinding } from './bindings.ts';

const { Text } = Typography;

interface BindingRowProps {
    info: ActionInfo;
    binding: string | null;
    isOn?: boolean;
    isPressed: boolean;
    capturing: boolean;
    onRebind: () => void;
    onCancel: () => void;
    /** Missing for an action that must stay bound. */
    onClear?: () => void;
    axis?: AxisBinding | null;
    onAxisChange?: (axis: AxisBinding) => void;
}

export function BindingRow({ info, binding, isOn, isPressed, capturing, onRebind, onCancel, onClear, axis, onAxisChange }: BindingRowProps) {
    return (
        <div
            data-action={info.action}
            style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px 12px', padding: '3px 0' }}
        >
            <div style={{ flex: '0 0 136px' }}>
                <Tooltip title={info.hint} placement="topLeft" trigger={['hover', 'focus']} zIndex={TOOLTIP_Z_INDEX}>
                    <Text strong tabIndex={0} style={{ cursor: 'help' }}>{info.label}</Text>
                </Tooltip>
            </div>
            <Tag color={capturing ? 'processing' : isOn || isPressed ? 'success' : binding ? 'default' : undefined} style={{ minWidth: 110 }}>
                {capturing ? (info.input === 'axis' ? 'Move an axis...' : 'Press a button...') : binding ? `${binding}${isOn ? ' (on)' : ''}` : 'Unbound'}
            </Tag>
            <Space>
                {capturing
                    ? <Button size="small" onClick={onCancel}>Cancel</Button>
                    : <Button size="small" aria-label={`Rebind ${info.label}`} onClick={onRebind}>Rebind</Button>}
                <Button
                    size="small"
                    aria-label={`Clear ${info.label}`}
                    disabled={!onClear || binding === null}
                    onClick={onClear}
                >
                    Clear
                </Button>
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
                        style={{ width: 120, margin: '0 6px' }}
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

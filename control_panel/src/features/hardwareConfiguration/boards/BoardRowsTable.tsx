/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Select, Switch, Table } from 'antd';
import {
    boardRows,
    slotCount,
    withRowEnabled,
    withRowSlot,
    type BoardInfo,
    type BoardRow,
    type HardwareDoc,
} from './boardsModel.ts';

interface Props {
    doc: HardwareDoc;
    board: BoardInfo;
    disabled: boolean;
    onEdit: (next: HardwareDoc) => void;
}

const slotOptions = (board: BoardInfo, bus: string) =>
    Array.from({ length: slotCount(board, bus) }, (_, index) => ({ value: index + 1, label: String(index + 1) }));

export const BoardRowsTable: React.FC<Props> = ({ doc, board, disabled, onEdit }) => {
    const busOptions = board.buses.map((bus) => ({ value: bus.id, label: bus.id }));
    const columns = [
        { title: 'Joint', dataIndex: 'id', key: 'id' },
        { title: 'Servo', dataIndex: 'servoType', key: 'servoType', render: (type: string) => `${type}°` },
        {
            title: 'Bus',
            key: 'bus',
            render: (_: unknown, row: BoardRow) => (
                <Select
                    size="small"
                    value={row.bus}
                    options={busOptions}
                    disabled={disabled}
                    style={{ width: 110 }}
                    onChange={(bus) => onEdit(withRowSlot(doc, row.id, bus, 1))}
                />
            ),
        },
        {
            title: 'Pad / channel',
            key: 'slot',
            render: (_: unknown, row: BoardRow) => (
                <Select
                    size="small"
                    value={row.slot}
                    options={slotOptions(board, row.bus)}
                    disabled={disabled}
                    style={{ width: 80 }}
                    onChange={(slot) => onEdit(withRowSlot(doc, row.id, row.bus, slot))}
                />
            ),
        },
        {
            title: 'Enabled',
            key: 'enabled',
            render: (_: unknown, row: BoardRow) => (
                <Switch
                    size="small"
                    checked={row.enabled}
                    disabled={disabled}
                    onChange={(enabled) => onEdit(withRowEnabled(doc, row.id, enabled))}
                />
            ),
        },
    ];
    return (
        <Table
            size="small"
            pagination={false}
            rowKey="id"
            columns={columns}
            dataSource={boardRows(doc, board.id)}
        />
    );
};

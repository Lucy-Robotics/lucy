/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo } from 'react';
import { Switch, Table } from 'antd';
import './boardRowsTable.css';
import {
    boardRows,
    SERVO_TYPES,
    slotCount,
    withRowEnabled,
    withRowServoType,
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

const columnWidths = { id: '30%', servo: '16%', bus: '20%', slot: '20%', enabled: '14%' };

function BoardRowsTableView({ doc, board, disabled, onEdit }: Props) {
    const rows = useMemo(() => boardRows(doc, board.id), [doc, board.id]);
    const columns = useMemo(
        () => [
            { title: 'Joint', dataIndex: 'id', key: 'id', width: columnWidths.id },
            {
                title: 'Servo',
                key: 'servoType',
                width: columnWidths.servo,
                render: (_: unknown, row: BoardRow) => (
                    <select
                        className="board-rows__select"
                        aria-label={`Servo type of ${row.id}`}
                        value={row.servoType}
                        disabled={disabled}
                        onChange={(event) => onEdit(withRowServoType(doc, row.id, event.target.value))}
                    >
                        {SERVO_TYPES.map((type) => (
                            <option key={type} value={type}>
                                {type}°
                            </option>
                        ))}
                    </select>
                ),
            },
            {
                title: 'Bus',
                key: 'bus',
                width: columnWidths.bus,
                render: (_: unknown, row: BoardRow) => (
                    <select
                        className="board-rows__select"
                        value={row.bus}
                        disabled={disabled}
                        onChange={(event) => onEdit(withRowSlot(doc, row.id, event.target.value, 1))}
                    >
                        {board.buses.map((bus) => (
                            <option key={bus.id} value={bus.id}>
                                {bus.id}
                            </option>
                        ))}
                    </select>
                ),
            },
            {
                title: 'Pad / channel',
                key: 'slot',
                width: columnWidths.slot,
                render: (_: unknown, row: BoardRow) => (
                    <select
                        className="board-rows__select"
                        value={row.slot}
                        disabled={disabled}
                        onChange={(event) => onEdit(withRowSlot(doc, row.id, row.bus, Number(event.target.value)))}
                    >
                        {Array.from({ length: slotCount(board, row.bus) }, (_, index) => (
                            <option key={index + 1} value={index + 1}>
                                {index + 1}
                            </option>
                        ))}
                    </select>
                ),
            },
            {
                title: 'Enabled',
                key: 'enabled',
                width: columnWidths.enabled,
                render: (_: unknown, row: BoardRow) => (
                    <Switch
                        size="small"
                        checked={row.enabled}
                        disabled={disabled}
                        onChange={(enabled) => onEdit(withRowEnabled(doc, row.id, enabled))}
                    />
                ),
            },
        ],
        [doc, board, disabled, onEdit],
    );
    return (
        <Table
            size="small"
            pagination={false}
            tableLayout="fixed"
            rowKey="id"
            columns={columns}
            dataSource={rows}
        />
    );
}

export const BoardRowsTable = React.memo(BoardRowsTableView);

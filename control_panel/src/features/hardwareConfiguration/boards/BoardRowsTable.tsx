/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo } from 'react';
import { Switch, Table } from 'antd';
import { ScrollShadowBox } from '../../../Components/ScrollShadowBox.tsx';
import './boardRowsTable.css';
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

const TABLE_MAX_HEIGHT = 'min(60vh, 520px)';

const columnWidths = { id: '34%', servo: '12%', bus: '20%', slot: '20%', enabled: '14%' };

function BoardRowsTableView({ doc, board, disabled, onEdit }: Props) {
    const rows = useMemo(() => boardRows(doc, board.id), [doc, board.id]);
    const columns = useMemo(
        () => [
            { title: 'Joint', dataIndex: 'id', key: 'id', width: columnWidths.id },
            {
                title: 'Servo',
                dataIndex: 'servoType',
                key: 'servoType',
                width: columnWidths.servo,
                render: (type: string) => `${type}°`,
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
        <ScrollShadowBox maxHeight={TABLE_MAX_HEIGHT} className="board-rows">
            <Table
                size="small"
                pagination={false}
                tableLayout="fixed"
                rowKey="id"
                columns={columns}
                dataSource={rows}
            />
        </ScrollShadowBox>
    );
}

export const BoardRowsTable = React.memo(BoardRowsTableView);

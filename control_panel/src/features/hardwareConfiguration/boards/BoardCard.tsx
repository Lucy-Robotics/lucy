/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Alert, Button, Card, Input, InputNumber, Progress, Space, Switch, Typography } from 'antd';
import { BoardRowsTable } from './BoardRowsTable.tsx';
import { BoardSensorsCard } from './BoardSensorsCard.tsx';
import {
    hasPca,
    missingSerial,
    pcaRemovalBlockers,
    PCA_DEFAULT_ADDRESS,
    PCA_KIND,
    sharedSliceWarnings,
    slotConflicts,
    uf2Path,
    withoutPca,
    withPca,
    withSerial,
    type BoardInfo,
} from './boardsModel.ts';
import type { BoardsEditor } from './useBoardsEditor.ts';
import type { BoardSensors } from './sensorsModel.ts';

interface Props {
    board: BoardInfo;
    editor: BoardsEditor;
    sensors: BoardSensors | undefined;
}

const hex = (address: number) => `0x${address.toString(16).toUpperCase()}`;

export const BoardCard: React.FC<Props> = ({ board, editor, sensors }) => {
    const doc = editor.doc!;
    const busy = editor.stage === 'saving' || editor.stage === 'activating' || editor.stage === 'building';
    const pca = board.buses.find((bus) => bus.kind === PCA_KIND);
    const conflicts = slotConflicts(doc, board.id);
    const warnings = sharedSliceWarnings(doc, board.id);
    const blockers = pcaRemovalBlockers(doc, board.id);
    const noSerial = missingSerial(board);
    const canBuild = conflicts.length === 0 && !noSerial && !busy;

    const togglePca = (enabled: boolean) => {
        if (enabled) editor.edit(withPca(doc, board.id, PCA_DEFAULT_ADDRESS));
        else editor.edit(withoutPca(doc, board.id));
    };

    return (
        <Card title={board.id} style={{ marginBottom: 16 }}>
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                <Space wrap size="large">
                    <label>
                        USB serial{' '}
                        <Input
                            value={board.serialId}
                            placeholder="e.g. TORSO01"
                            disabled={busy}
                            style={{ width: 180 }}
                            onChange={(event) => editor.edit(withSerial(doc, board.id, event.target.value))}
                        />
                    </label>
                    <label>
                        PCA9685 over I2C{' '}
                        <Switch
                            checked={hasPca(board)}
                            disabled={busy || (hasPca(board) && blockers.length > 0)}
                            onChange={togglePca}
                        />
                    </label>
                    {pca && (
                        <label>
                            Address{' '}
                            <InputNumber
                                min={0x40}
                                max={0x7f}
                                value={pca.address}
                                formatter={(value) => hex(Number(value))}
                                parser={(text) => parseInt((text ?? '').replace(/^0x/i, ''), 16) || 0}
                                disabled={busy}
                                onChange={(address) => address && editor.edit(withPca(doc, board.id, address))}
                            />
                        </label>
                    )}
                </Space>
                {hasPca(board) && blockers.length > 0 && (
                    <Typography.Text type="secondary">
                        The PCA9685 stays while joints use it: {blockers.join(', ')}.
                    </Typography.Text>
                )}
                {noSerial && (
                    <Alert
                        type="warning"
                        showIcon
                        message="Enter a USB serial before building: a board without one is skipped by the build and flash."
                    />
                )}
                {conflicts.map((problem) => (
                    <Alert key={problem} type="error" showIcon message={problem} />
                ))}
                {warnings.map((problem) => (
                    <Alert key={problem} type="warning" showIcon message={problem} />
                ))}
                <BoardSensorsCard sensors={sensors} />
                <BoardRowsTable doc={doc} board={board} disabled={busy} onEdit={editor.edit} />
                <Space wrap>
                    <Button disabled={!canBuild || !editor.dirty} onClick={() => editor.apply(board.id, 'save')}>
                        Save and activate
                    </Button>
                    <Button disabled={!canBuild} onClick={() => editor.apply(board.id, 'build')}>
                        Build UF2 only
                    </Button>
                    <Button type="primary" disabled={!canBuild} onClick={() => editor.apply(board.id, 'flash')}>
                        Build and flash
                    </Button>
                </Space>
                {editor.stage === 'building' && <Progress percent={Math.round(editor.progress * 100)} size="small" />}
                {editor.stage === 'done' && (
                    <Alert
                        type="success"
                        showIcon
                        message={editor.detail}
                        description={`UF2 for BOOTSEL: ${uf2Path(doc, board.id)}`}
                    />
                )}
                {editor.stage === 'failed' && <Alert type="error" showIcon message={editor.detail} />}
                {busy && <Typography.Text type="secondary">{editor.detail}</Typography.Text>}
            </Space>
        </Card>
    );
};

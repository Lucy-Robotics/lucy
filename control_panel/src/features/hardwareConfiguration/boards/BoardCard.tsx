/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Alert, Button, Card, InputNumber, Select, Space, Switch, Tag, Typography } from 'antd';
import { EdgeShadowFrame } from '../../../Components/EdgeShadowFrame.tsx';
import { choiceKey, connectedState, selectedChoice, serialFor, supportedBoards, type DetectedBoard } from './detectedBoards.ts';
import { BoardRowsTable } from './BoardRowsTable.tsx';
import { BoardWorkflowProgress } from './BoardWorkflowProgress.tsx';
import { useScrollIntoViewWhen } from './useScrollIntoViewWhen.ts';
import { ServoSetupWizard } from './ServoSetupWizard.tsx';
import {
    hasPca,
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
import type { UrdfLimit } from './servoSetupModel.ts';
import type { BoardsEditor } from './useBoardsEditor.ts';

interface Props {
    board: BoardInfo;
    editor: BoardsEditor;
    sensorsView: React.ReactNode;
    detected: DetectedBoard[];
    urdfLimits?: Map<string, UrdfLimit>;
}

const NO_LIMITS = new Map<string, UrdfLimit>();

const hex = (address: number) => `0x${address.toString(16).toUpperCase()}`;

export const BoardCard: React.FC<Props> = ({ board, editor, sensorsView, detected, urdfLimits = NO_LIMITS }) => {
    const doc = editor.doc!;
    const busy = editor.stage === 'saving' || editor.stage === 'activating' || editor.stage === 'building';
    const progressRef = useScrollIntoViewWhen(busy);
    const pca = board.buses.find((bus) => bus.kind === PCA_KIND);
    const conflicts = slotConflicts(doc, board.id);
    const warnings = sharedSliceWarnings(doc, board.id);
    const blockers = pcaRemovalBlockers(doc, board.id);
    const choices = supportedBoards(detected);
    const link = connectedState(detected, board.serialId);
    const selected = selectedChoice(choices, board.id, board.serialId);
    const selectedKey = selected ? choiceKey(selected) : undefined;
    const canBuild = conflicts.length === 0 && !busy;

    const togglePca = (enabled: boolean) => {
        if (enabled) editor.edit(withPca(doc, board.id, PCA_DEFAULT_ADDRESS));
        else editor.edit(withoutPca(doc, board.id));
    };

    return (
        <EdgeShadowFrame>
        <Card title={board.id} style={{ marginBottom: 16 }}>
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                <Space wrap size="large">
                    <label>
                        Connected board{' '}
                        <Select
                            value={selectedKey}
                            placeholder="Select the board to use"
                            disabled={busy}
                            style={{ width: 320 }}
                            options={choices.map((choice) => ({
                                value: choiceKey(choice),
                                label: `${choice.label}${choice.location ? ` (${choice.location})` : ''}`,
                            }))}
                            notFoundContent="No supported board detected: plug it in (hold BOOTSEL for a new one)"
                            onChange={(key: string) => {
                                const choice = choices.find((candidate) => choiceKey(candidate) === key);
                                if (choice) editor.edit(withSerial(doc, board.id, serialFor(choice, board.id)));
                            }}
                        />
                    </label>
                    <Tag color={link === 'connected' ? 'green' : link === 'new-board' ? 'blue' : 'default'}>
                        {link === 'connected' ? 'Board connected' : link === 'new-board' ? 'New board ready for its first flash' : 'Board not detected'}
                    </Tag>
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
                    <Typography.Text type="secondary" title={blockers.join('\n')}>
                        {`PCA9685 in use by ${blockers.length} joint${blockers.length === 1 ? '' : 's'}`}
                    </Typography.Text>
                )}
                {conflicts.map((problem) => (
                    <Alert key={problem} type="error" showIcon message={problem} />
                ))}
                {warnings.map((problem) => (
                    <Alert key={problem} type="warning" showIcon message={problem} />
                ))}
                {sensorsView}
                <BoardRowsTable doc={doc} board={board} disabled={busy} onEdit={editor.edit} />
                <ServoSetupWizard doc={doc} board={board} onEdit={editor.edit} urdfLimits={urdfLimits} appliedDoc={editor.appliedDoc} />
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
                {editor.stage !== 'idle' && editor.steps.length > 0 && (
                    <div ref={progressRef} style={{ scrollMarginBottom: 24 }}>
                        <BoardWorkflowProgress steps={editor.steps} running={busy} />
                    </div>
                )}
                {editor.stage === 'done' && (
                    <Alert
                        type="success"
                        showIcon
                        message={editor.detail}
                        description={`UF2 for BOOTSEL: ${uf2Path(doc, board.id)}`}
                    />
                )}
                {editor.stage === 'failed' && <Alert type="error" showIcon message={editor.detail} />}
            </Space>
        </Card>
        </EdgeShadowFrame>
    );
};

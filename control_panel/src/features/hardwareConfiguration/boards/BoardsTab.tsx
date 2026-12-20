/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Alert, Button, Empty, Spin } from 'antd';
import { BoardCard } from './BoardCard.tsx';
import { listBoards } from './boardsModel.ts';
import { useBoardSensors } from './useBoardSensors.ts';
import { useDetectedBoards } from './useDetectedBoards.ts';
import { useBoardsEditor } from './useBoardsEditor.ts';

export const BoardsTab: React.FC = () => {
    const editor = useBoardsEditor();
    const sensors = useBoardSensors();
    const { boards: detected } = useDetectedBoards();

    if (editor.loadError) {
        return (
            <Alert
                type="error"
                showIcon
                message={editor.loadError}
                action={<Button onClick={editor.reload}>Retry</Button>}
            />
        );
    }
    if (!editor.doc) return <Spin />;

    const boards = listBoards(editor.doc);
    if (boards.length === 0) {
        return <Empty description="No board of the active config declares buses (Servo2040 boards)." />;
    }
    return (
        <div style={{ overflowY: 'auto', height: '100%' }}>
            {boards.map((board) => (
                <BoardCard key={board.id} board={board} editor={editor} sensors={sensors[board.id]} detected={detected} />
            ))}
        </div>
    );
};

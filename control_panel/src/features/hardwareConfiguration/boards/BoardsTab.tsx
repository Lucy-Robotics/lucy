/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Alert, Button, Empty, Spin } from 'antd';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { useRobotDescription } from '../../../hooks/useUrdfJointLimits.ts';
import { BoardCard } from './BoardCard.tsx';
import { listBoards } from './boardsModel.ts';
import { LiveBoardSensors } from './LiveBoardSensors.tsx';
import { useDetectedBoards } from './useDetectedBoards.ts';
import { useBoardsEditor } from './useBoardsEditor.ts';

export const BoardsTab: React.FC = () => {
    const editor = useBoardsEditor();
    const { boards: detected } = useDetectedBoards();
    const { isConnected } = useRosConnection();
    const { jointLimits } = useRobotDescription(isConnected);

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
        <div>
            {boards.map((board) => (
                <BoardCard
                    key={board.id}
                    board={board}
                    editor={editor}
                    detected={detected}
                    urdfLimits={jointLimits}
                    sensorsView={<LiveBoardSensors boardId={board.id} />}
                />
            ))}
        </div>
    );
};

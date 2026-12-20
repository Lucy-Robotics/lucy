/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { BoardSensorsCard } from './BoardSensorsCard.tsx';
import { useBoardSensors } from './useBoardSensors.ts';

export const LiveBoardSensors: React.FC<{ boardId: string }> = ({ boardId }) => {
    const sensors = useBoardSensors();
    return <BoardSensorsCard sensors={sensors[boardId]} />;
};

/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useMemo } from 'react';
import type { JointControlState } from '../Constants/robotTypes';
import type { JointPositions } from '../Utils/jointStateMessage';
import { actualPoseOf, isPoseReached, targetPoseOf } from '../Utils/targetPose';
import { useJointMove, type JointMoveStore } from './useJointMove';

export function useActiveTargetPose(
    store: JointMoveStore,
    joints: JointControlState[],
    isSending: boolean,
): JointPositions | null {
    const move = useJointMove(store);
    const target = targetPoseOf(joints, move);
    const isPending = isSending && (move !== null || !isPoseReached(target, actualPoseOf(joints)));
    const key = isPending ? JSON.stringify(target) : null;
    return useMemo(() => (key === null ? null : JSON.parse(key) as JointPositions), [key]);
}

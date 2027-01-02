/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '../../Constants/robotTypes.ts';
import { JointCategory } from './JointCategory.tsx';

const JOINTS: JointControlState[] = Array.from({ length: 6 }, (_, i) => ({
    name: `placeholder-${i}`,
    displayName: 'joint name',
    currentValue: 0,
    targetValue: 0,
    minValue: -1,
    maxValue: 1,
    type: 'revolute',
    category: 'Joints',
}));

const ignore = () => undefined;

/** The real joint card painted grey by `.joint-skeleton`, so it has the size of what replaces it. */
export const JointPanelSkeleton = () => (
    <div className="joint-skeleton joint-values-pending" aria-hidden inert>
        <JointCategory category="Joints" joints={JOINTS} onJointValueChange={ignore} onResetCategory={ignore} onResetJoint={ignore} showDegrees disabled />
    </div>
);

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointPositions } from '../Utils/jointStateMessage.ts';

export interface MoveListener {
    onPose: (pose: JointPositions) => void;
    onBlocked: (joint: string) => void;
    /** With why, when the move did not run to its end. */
    onEnd: (failure?: string) => void;
}

/** A rule a module keeps while the user moves a joint. The module then drives every move itself. */
export interface JointConstraint {
    /** Why whatever moves the joints without this rule is locked meanwhile. */
    reason: string;
    /** Moves the joint `name` to `value`. Returns how to cancel the move. */
    move: (name: string, value: number, listener: MoveListener) => () => void;
    /** Where that move would end, without moving anything. Null when it cannot tell. */
    preview: (name: string, value: number) => Promise<JointPositions | null>;
    /** What to tell the user when `name` cannot go as far as asked. */
    blockedMessage: (name: string) => string;
}

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** A rule a module keeps while the user moves a joint. The planner then times every move. */
export interface JointConstraint {
    /** Why whatever moves the joints without this rule is locked meanwhile. */
    reason: string;
    /** The link that stays in place while `name` moves, empty when the rule leaves this joint free. */
    heldLinkFor: (name: string) => string;
    /** What to tell the user when `name` cannot go as far as asked. */
    blockedMessage: (name: string) => string;
}

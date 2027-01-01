/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import { canHover } from '../Utils/canHover.ts';

/** Takes no room: what carries it stays where it is. */
export const NewDot = () => <span className="new-dot" title="New" aria-hidden />;

export const NewLabel = ({ children, onSeen }: { children?: ReactNode; onSeen?: () => void }) => (
    <div onMouseEnter={canHover ? onSeen : undefined} onClick={onSeen}>
        <span className="new-label">
            <NewDot />
            {children}
            <span className="visually-hidden">, new</span>
        </span>
    </div>
);

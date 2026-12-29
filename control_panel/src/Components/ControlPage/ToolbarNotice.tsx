/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import { CloseOutlined } from '@ant-design/icons';

interface ToolbarNoticeProps {
    /** An `error` is an alert; an `offer` hides while the toolbar shows an alert. */
    tone: 'offer' | 'error';
    onDismiss: () => void;
    children: ReactNode;
}

export const ToolbarNotice = ({ tone, onDismiss, children }: ToolbarNoticeProps) => (
    <div className={`chamfer-box toolbar-notice is-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
        {children}
        <button type="button" className="toolbar-notice-dismiss" aria-label="Dismiss" onClick={onDismiss}>
            <CloseOutlined />
        </button>
    </div>
);

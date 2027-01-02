/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useRef, useState } from 'react';
import { Button, Popover } from 'antd';
import { MoreOutlined } from '@ant-design/icons';

export const ViewSettingsButton: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [open, setOpen] = useState(false);
    const buttonRef = useRef<HTMLButtonElement>(null);

    const closeOnEscape = (e: React.KeyboardEvent) => {
        if (!open || e.key !== 'Escape') return;
        e.stopPropagation();
        setOpen(false);
        buttonRef.current?.focus();
    };

    return (
        <span className="viewer-settings-slot" onKeyDown={closeOnEscape}>
            <Popover
                trigger="click"
                placement="bottomRight"
                arrow={false}
                align={{ overflow: { shiftY: true } }}
                open={open}
                onOpenChange={setOpen}
                content={(
                    <div role="group" aria-label="View settings" className="viewer-settings-content">
                        {children}
                    </div>
                )}
            >
                <Button
                    ref={buttonRef}
                    className="nav-item-btn"
                    aria-label="View settings"
                    aria-expanded={open}
                    icon={<MoreOutlined />}
                />
            </Popover>
        </span>
    );
};

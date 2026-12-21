/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';

interface ChamferCheckboxProps {
    checked: boolean;
    onChange: (checked: boolean) => void;
    disabled?: boolean;
    children: ReactNode;
}

/** The square checkbox of the Windows app, with its label. */
export function ChamferCheckbox({ checked, onChange, disabled = false, children }: ChamferCheckboxProps) {
    return (
        <label
            // In a window's title, a press on the box must not drag the window.
            onMouseDown={(e) => e.stopPropagation()}
            className={`chamfer-checkbox${disabled ? ' disabled' : ''}`}
        >
            <input
                type="checkbox"
                className="chamfer-box"
                checked={checked}
                disabled={disabled}
                onChange={(e) => onChange(e.target.checked)}
            />
            {children}
        </label>
    );
}

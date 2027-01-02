/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

interface ChamferCheckboxProps {
    checked: boolean;
    onChange: (checked: boolean) => void;
    disabled?: boolean;
    label: string;
}

/** The square checkbox of the Windows app, with its label. */
export function ChamferCheckbox({ checked, onChange, disabled = false, label }: ChamferCheckboxProps) {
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
            {label}
        </label>
    );
}

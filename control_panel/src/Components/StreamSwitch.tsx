/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import {
    fonts,
} from '../Constants/theme.ts';

interface StreamSwitchProps {
    labelA?: string;
    labelB?: string;
    /** false → labelA is active; true → labelB is active */
    value: boolean;
    onChange: (value: boolean) => void;
}

const choiceColors = (isChosen: boolean): React.CSSProperties => ({
    backgroundColor: isChosen ? 'var(--color-highlight-fill, var(--color-highlight))' : 'transparent',
    color: isChosen ? 'var(--color-text-on-highlight)' : 'var(--color-text-secondary)',
});

/** Two-label toggle. Clicking either side always switches to the other state. */
export const StreamSwitch: React.FC<StreamSwitchProps> = ({ labelA, labelB = 'ON', value, onChange }) => (
    <div
        className="tui-toggle"
        style={{
            display: 'inline-flex',
            backgroundColor: 'var(--color-main)',
        }}
    >
        <button
            className={`tui-toggle-button${value ? '' : labelA ? ' on' : ' off'}`}
            onClick={() => onChange(!value)}
            style={{
                padding: '2px 8px',
                fontSize: 10,
                fontFamily: fonts.mono,
                fontWeight: 'bold',
                ...(labelA ? choiceColors(!value) : {
                    backgroundColor: !value ? 'var(--color-error-fill, var(--color-status-error))' : 'transparent',
                    color: !value ? 'var(--color-text-on-error, #ffffff)' : 'var(--color-text-secondary)',
                }),
                border: 'none',
                cursor: 'pointer',
            }}
        >
            {labelA ?? 'OFF'}
        </button>
        <div style={{ width: 1, backgroundColor: 'var(--color-secondary)' }} />
        <button
            className={`tui-toggle-button${value ? ' on' : ''}`}
            onClick={() => onChange(!value)}
            style={{
                padding: '2px 8px',
                fontSize: 10,
                fontFamily: fonts.mono,
                fontWeight: 'bold',
                ...choiceColors(value),
                boxShadow: 'none',
                border: 'none',
                cursor: 'pointer',
            }}
        >
            {labelB}
        </button>
    </div>
);

export default StreamSwitch;


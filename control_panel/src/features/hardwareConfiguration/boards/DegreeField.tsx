/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import { InputNumber } from 'antd';

interface Props {
    label: string;
    value: number;
    min: number;
    max: number;
    onCommit: (value: number) => void;
    suffix?: string;
    step?: number;
}

export const DegreeField: React.FC<Props> = ({ label, value, min, max, onCommit, suffix = '°', step = 1 }) => {
    const [draft, setDraft] = useState<number | null>(value);

    useEffect(() => setDraft(value), [value]);

    const commit = () => {
        if (draft === null) setDraft(value);
        else onCommit(draft);
    };

    return (
        <InputNumber
            aria-label={label}
            title={label}
            size="small"
            style={{ width: 92 }}
            min={min}
            max={max}
            step={step}
            value={draft}
            suffix={suffix || undefined}
            onChange={setDraft}
            onBlur={commit}
            onPressEnter={commit}
        />
    );
};

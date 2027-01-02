/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Segmented, Slider, Typography } from 'antd';
import { marksOf, TEST_EFFECTS, withValue } from './triggerEffects.ts';

const { Text } = Typography;
const ROW_HEIGHT = 24;
const ROWS = Math.max(...TEST_EFFECTS.map(({ settings }) => settings.length));
const OPTIONS = TEST_EFFECTS.map(({ label }, value) => ({ value, label }));
const START_VALUES = TEST_EFFECTS.map(({ settings }) => settings.map(({ start }) => start));

export function TriggerTest({ name, onChange }: { name: string; onChange: (bytes: number[], marks: number[]) => void }) {
    const [chosen, setChosen] = useState(0);
    const [values, setValues] = useState(START_VALUES);
    const effect = TEST_EFFECTS[chosen];

    const play = (next: number, settings: number[]) => onChange(TEST_EFFECTS[next].bytes(...settings), marksOf(TEST_EFFECTS[next], settings));
    const choose = (next: number) => {
        setChosen(next);
        play(next, values[next]);
    };
    const move = (index: number, value: number) => {
        const moved = withValue(effect, values[chosen], index, value);
        setValues(values.map((kept, at) => (at === chosen ? moved : kept)));
        play(chosen, moved);
    };

    return (
        <div style={{ flex: '1 1 240px', maxWidth: 400 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text strong>{name}</Text>
                <Segmented size="small" aria-label={name} options={OPTIONS} value={chosen} onChange={choose} />
            </div>
            <div style={{ height: ROW_HEIGHT * ROWS, marginTop: 4 }}>
                {effect.settings.map(({ label, min, max, show }, index) => (
                    <div key={`${effect.id} ${label}`} style={{ display: 'flex', alignItems: 'center', gap: 12, height: ROW_HEIGHT }}>
                        <Text type="secondary" style={{ width: 72 }}>{label}</Text>
                        <Slider
                            ariaLabelForHandle={`${name} ${label.toLowerCase()}`}
                            style={{ flex: 1, margin: 0 }}
                            min={min}
                            max={max}
                            value={values[chosen][index]}
                            onChange={(value) => move(index, value)}
                            tooltip={{ open: false }}
                        />
                        <Text type="secondary" style={{ width: 48, textAlign: 'right' }}>{show(values[chosen][index])}</Text>
                    </div>
                ))}
            </div>
        </div>
    );
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface EffectSetting {
    label: string;
    min: number;
    max: number;
    start: number;
    show: (value: number) => string;
    staysAbovePrevious?: boolean;
    isPosition?: boolean;
}

export interface TestEffect {
    id: string;
    label: string;
    settings: EffectSetting[];
    bytes: (...values: number[]) => number[];
}

const ZONES = 10;
const position = (label: string, min: number, max: number, start: number, staysAbovePrevious = false): EffectSetting =>
    ({ label, min, max, start, staysAbovePrevious, isPosition: true, show: (zone) => `${zone * ZONES} %` });
const level = (label: string, start: number): EffectSetting => ({ label, min: 1, max: 8, start, show: (value) => `${value} / 8` });
const frequency = (start: number): EffectSetting => ({ label: 'Frequency', min: 1, max: 255, start, show: (value) => `${value} Hz` });

const littleEndian = (bits: number, count: number) => Array.from({ length: count }, (_, byte) => (bits >>> (8 * byte)) & 0xff);
const between = (start: number, end: number) => littleEndian((1 << start) | (1 << end), 2);

function fromZone(start: number, force: number) {
    let zones = 0;
    let forces = 0;
    for (let zone = start; zone < ZONES; zone++) {
        zones |= 1 << zone;
        forces |= (force - 1) << (3 * zone);
    }
    return [...littleEndian(zones, 2), ...littleEndian(forces, 4)];
}

export const TEST_EFFECTS: TestEffect[] = [
    { id: 'free', label: 'Free', settings: [], bytes: () => [] },
    {
        id: 'stiff',
        label: 'Stiff',
        settings: [position('Start', 0, 9, 2), level('Strength', 8)],
        bytes: (start, force) => [0x21, ...fromZone(start, force)],
    },
    {
        id: 'click',
        label: 'Click',
        settings: [position('Start', 2, 7, 2), position('End', 3, 8, 5, true), level('Strength', 8)],
        bytes: (start, end, force) => [0x25, ...between(start, end), force - 1],
    },
    {
        id: 'bow',
        label: 'Bow',
        settings: [position('Start', 0, 7, 1), position('End', 1, 8, 6, true), level('Strength', 6), level('Snap back', 8)],
        bytes: (start, end, force, snap) => [0x22, ...between(start, end), ...littleEndian((force - 1) | ((snap - 1) << 3), 2)],
    },
    {
        id: 'buzz',
        label: 'Buzz',
        settings: [position('Start', 0, 9, 1), level('Strength', 3), frequency(30)],
        bytes: (start, force, hertz) => [0x26, ...fromZone(start, force), 0, 0, hertz],
    },
];

export const marksOf = ({ settings }: TestEffect, values: number[]) =>
    values.filter((_, index) => settings[index].isPosition).map((zone) => zone / ZONES);

export function withValue({ settings }: TestEffect, values: number[], index: number, value: number): number[] {
    const next = [...values];
    next[index] = value;
    if (settings[index].staysAbovePrevious) next[index - 1] = Math.min(next[index - 1], value - 1);
    if (settings[index + 1]?.staysAbovePrevious) next[index + 1] = Math.max(next[index + 1], value + 1);
    return next;
}

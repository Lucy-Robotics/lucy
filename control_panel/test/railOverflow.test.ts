/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { splitRailOverflow } from '../src/Components/ControlPage/railOverflow.ts';

const groups = [
    { key: 'pose', label: 'Pose', items: ['reset', 'hand'] },
    { key: 'windows', label: 'Windows', items: ['logs', 'camera', 'debug'] },
];

test('every item shows when the rail has room', () => {
    assert.deepEqual(splitRailOverflow(groups, 5), { shown: groups, hidden: [] });
});

test('items past the room move behind the More button, which takes one slot', () => {
    const { shown, hidden } = splitRailOverflow(groups, 4);
    assert.deepEqual(shown.map((group) => group.items), [['reset', 'hand'], ['logs']]);
    assert.deepEqual(hidden, ['camera', 'debug']);
});

test('a group left empty is dropped', () => {
    const { shown, hidden } = splitRailOverflow(groups, 2);
    assert.deepEqual(shown.map((group) => group.key), ['pose']);
    assert.deepEqual(hidden, ['hand', 'logs', 'camera', 'debug']);
});

test('a pinned group stays on the rail when the others overflow', () => {
    const pinned = { key: 'addons', label: 'Addons', items: ['addons'], pinEnd: true };
    const { shown, hidden } = splitRailOverflow([...groups, pinned], 4);
    assert.deepEqual(shown.map((group) => group.items), [['reset', 'hand'], ['addons']]);
    assert.deepEqual(hidden, ['logs', 'camera', 'debug']);
});

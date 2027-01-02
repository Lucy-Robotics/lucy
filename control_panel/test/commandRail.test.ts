/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { CommandRail } from '../src/Components/ControlPage/CommandRail.tsx';

test('on a phone, MORE shows the hidden buttons with their short titles and closes after a click', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 230 });
    const clicked: string[] = [];
    const items = ['Poses', 'Random', 'Stream', 'Gamepad'].map((name) => ({
        key: name, icon: null, label: `${name}: a long sentence`, caption: name.toUpperCase(), onClick: () => clicked.push(name),
    }));
    const groups = [{ key: 'all', label: 'All', items: [...items, { ...items[0], key: 'last', caption: 'LAST' }] }];
    const view = await render(React.createElement(CommandRail, { orientation: 'horizontal', groups }));
    const more = view.container.querySelector<HTMLButtonElement>('[aria-label="More"]')!;
    await act(async () => more.click());
    const popover = document.querySelector('[role="group"][aria-label="More"]')!;
    assert.deepEqual([...popover.querySelectorAll('button')].map((button) => button.textContent), ['GAMEPAD', 'LAST']);
    await act(async () => popover.querySelector('button')!.click());
    assert.deepEqual(clicked, ['Gamepad']);
    assert.equal(more.getAttribute('aria-pressed'), 'false');
    await view.unmount();
});

test('on a phone, the pinned group comes last, after MORE', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 250 });
    const items = ['Poses', 'Random', 'Stream', 'Gamepad'].map((label) => ({ key: label, icon: null, label }));
    const groups = [
        { key: 'features', label: 'Features', items },
        { key: 'addons', label: 'Addons', pinEnd: true, items: [{ key: 'addons', icon: null, label: 'Manage addons' }] },
    ];
    const view = await render(React.createElement(CommandRail, { orientation: 'horizontal', groups }));
    assert.deepEqual([...view.container.querySelectorAll('button')].map((button) => button.getAttribute('aria-label')), ['Poses', 'Random', 'More', 'Manage addons']);
    await view.unmount();
});

test('a rail button is named by its label and hides its icon from screen readers', async () => {
    const icon = React.createElement('span', { role: 'img' });
    const groups = [{ key: 'all', label: 'All', items: [{ key: 'gamepad', icon, label: 'Gamepad' }] }];
    const view = await render(React.createElement(CommandRail, { orientation: 'vertical', groups }));
    const button = view.container.querySelector('button')!;
    assert.equal(button.getAttribute('aria-label'), 'Gamepad');
    assert.ok(button.querySelector('[role="img"]')!.closest('[aria-hidden="true"]'));
    await view.unmount();
});

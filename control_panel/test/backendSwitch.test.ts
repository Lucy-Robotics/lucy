import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { MenuProps } from 'antd';
import { BackendMenuButton } from '../src/Components/ControlPage/BackendMenuButton.tsx';
import { backendSwitchMenu } from '../src/Utils/backendSwitchMenu.ts';
import { parseStackStatus } from '../src/Utils/stackStatus.ts';

const click = (menu: MenuProps, key: string) => menu.onClick!({ key } as Parameters<NonNullable<MenuProps['onClick']>>[0]);

test('the menu lists the installed backends with the running one selected', () => {
    const menu = backendSwitchMenu('emulator', ['emulator', 'hardware'], () => {});
    assert.deepEqual(menu.items!.map((item) => (item as { label: string }).label), ['Emulator', 'Hardware']);
    assert.deepEqual(menu.selectedKeys, ['emulator']);
});

test('picking the running backend does nothing, another one selects it', () => {
    const picked: string[] = [];
    const menu = backendSwitchMenu('emulator', ['emulator', 'hardware'], (backend) => picked.push(backend));
    click(menu, 'emulator');
    click(menu, 'hardware');
    assert.deepEqual(picked, ['hardware']);
});

test('the stack status carries the backends only when the launcher sends both', () => {
    const base = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Ready' };
    assert.deepEqual(parseStackStatus(JSON.stringify({ ...base, backend: 'gazebo', backends: ['emulator', 'gazebo'] })), {
        ...base, backend: 'gazebo', backends: ['emulator', 'gazebo'],
    });
    assert.deepEqual(parseStackStatus(JSON.stringify({ ...base, backend: 'gazebo', backends: [1] })), base);
});

test('the button is disabled when no other backend is installed', async () => {
    const view = await render(React.createElement(BackendMenuButton, {
        backend: 'emulator', backends: ['emulator'], switchingTo: null, blockedReason: null, onSelect: () => {},
    }));
    const button = view.container.querySelector('button')!;
    assert.ok(button.disabled);
    assert.equal(button.getAttribute('aria-label'), 'Backend: Emulator');
    await view.unmount();
});

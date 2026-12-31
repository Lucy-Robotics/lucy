import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { MenuProps } from 'antd';
import { BackendMenuButton } from '../src/Components/ControlPage/BackendMenuButton.tsx';
import { backendLabel, backendSwitchMenu } from '../src/Utils/backendSwitchMenu.ts';
import { parseStackStatus } from '../src/Utils/stackStatus.ts';

const click = (menu: MenuProps, key: string) => menu.onClick!({ key } as Parameters<NonNullable<MenuProps['onClick']>>[0]);

test('the menu lists the installed backends with the running one selected', () => {
    const menu = backendSwitchMenu('emulator', ['emulator', 'hardware'], () => {}, () => {});
    assert.deepEqual(menu.items!.slice(0, -2).map((item) => (item as { label: string }).label), ['Emulator', 'Hardware']);
    assert.deepEqual(menu.selectedKeys, ['emulator']);
});

test('a backend is shown with the name its module gives, else with its id', () => {
    assert.deepEqual(['mujoco', 'emulator', 'simulation'].map(backendLabel), ['MuJoCo', 'Emulator', 'Simulation']);
});

test('picking the running backend does nothing, another one selects it, manage opens the window', () => {
    const picked: string[] = [];
    const menu = backendSwitchMenu('emulator', ['emulator', 'hardware'], (backend) => picked.push(backend), () => picked.push('manage'));
    click(menu, 'emulator');
    click(menu, 'hardware');
    click(menu, 'manage-backends');
    assert.deepEqual(picked, ['hardware', 'manage']);
});

test('without modules to add, the menu only switches', () => {
    assert.deepEqual(backendSwitchMenu('emulator', ['emulator', 'hardware'], () => {}).items!.map((item) => item!.key), ['emulator', 'hardware']);
});

test('the stack status carries the backends only when the launcher sends both', () => {
    const base = { robot: 'inmoov_urdf', status: 'running', ready: true, label: 'Ready' };
    assert.deepEqual(parseStackStatus(JSON.stringify({ ...base, backend: 'gazebo', backends: ['emulator', 'gazebo'] })), {
        ...base, backend: 'gazebo', backends: ['emulator', 'gazebo'],
    });
    assert.deepEqual(parseStackStatus(JSON.stringify({ ...base, backend: 'gazebo', backends: [1] })), base);
});

test('the menu opens with a single backend, to add another one', async () => {
    const view = await render(React.createElement(BackendMenuButton, {
        backend: 'emulator', backends: ['emulator'], switchingTo: null, blockedReason: null, onSelect: () => {}, onManage: () => {},
    }));
    const button = view.container.querySelector('button')!;
    assert.ok(!button.disabled);
    assert.equal(button.getAttribute('aria-label'), 'Backend: Emulator');
    await view.unmount();
});

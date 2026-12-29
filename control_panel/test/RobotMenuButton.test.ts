import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { RobotMenuButton } from '../src/Components/ControlPage/RobotMenuButton.tsx';

const TWO_ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf'], supported: [], names: { marty_urdf: 'Marty' } };

async function renderButton(props: Partial<React.ComponentProps<typeof RobotMenuButton>> = {}) {
    const picked: string[] = [];
    let managed = 0;
    const view = await render(React.createElement(RobotMenuButton, {
        robotPackage: 'inmoov_urdf',
        robots: TWO_ROBOTS,
        switchingTo: null,
        blockedReason: null,
        onSelect: (robot: string) => picked.push(robot),
        onManage: () => managed++,
        ...props,
    }));
    const button = view.container.querySelector('button')!;
    return { ...view, button, picked, managed: () => managed };
}

test('the switcher waits for the robot list', async () => {
    const view = await renderButton({ robots: null });
    assert.ok(view.button.disabled);
    await view.unmount();
});

test('with a single robot the menu still offers to manage robots', async () => {
    const view = await renderButton({ robots: { active: 'inmoov_urdf', available: ['inmoov_urdf'], supported: ['marty_urdf'], names: {} } });
    await act(async () => view.button.click());
    assert.ok(await waitFor(() => !!document.querySelector('.ant-dropdown-menu')));

    const manage = [...document.querySelectorAll('.ant-dropdown-menu-item')].find((item) => item.textContent === 'Manage robots…');
    await act(async () => (manage as HTMLElement).click());

    assert.equal(view.managed(), 1);
    await view.unmount();
});

test('the switcher is disabled while a reason blocks the switch', async () => {
    const view = await renderButton({ blockedReason: 'Turn CONTROL off to switch robot' });
    assert.ok(view.button.disabled);
    await view.unmount();
});

test('the switcher names the target robot and a ring runs around it while loading', async () => {
    const view = await renderButton({ switchingTo: 'marty_urdf', isLoading: true, blockedReason: 'Switching to Marty…' });
    assert.match(view.button.textContent!, /Marty/);
    assert.ok(view.container.querySelector('.switch-ring'));
    assert.ok(view.button.disabled);
    assert.equal(view.button.getAttribute('aria-busy'), 'true');
    await view.unmount();
});

test('choosing a robot from the open menu selects it', async () => {
    const view = await renderButton();
    await act(async () => view.button.click());
    assert.ok(await waitFor(() => !!document.querySelector('.ant-dropdown-menu')));

    const marty = [...document.querySelectorAll('.ant-dropdown-menu-item')].find((item) => item.textContent === 'Marty');
    await act(async () => (marty as HTMLElement).click());

    assert.deepEqual(view.picked, ['marty_urdf']);
    await view.unmount();
});

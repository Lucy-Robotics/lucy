import './withoutMessageChannel.ts';
import { act, render, wait } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';

// Read once, when the button is imported: a mouse, unlike the other tests.
const touchMatchMedia = window.matchMedia;
window.matchMedia = ((query: string) => ({ ...touchMatchMedia(query), matches: query === '(hover: hover)' })) as typeof window.matchMedia;
const { LaunchMenuButton } = await import('../src/Components/ControlPage/LaunchMenuButton.tsx');
const { BackendMenuButton } = await import('../src/Components/ControlPage/BackendMenuButton.tsx');

async function renderMenu() {
    const view = await render(React.createElement(LaunchMenuButton, {
        kind: 'Robot', name: 'InMoov', menu: { items: [{ key: 'marty', label: 'Marty' }] }, blockedReason: null,
    }));
    const button = view.container.querySelector('button')!;
    return {
        hover: () => act(async () => { button.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })); }),
        click: () => act(async () => button.click()),
        isOpen: () => button.classList.contains('ant-dropdown-open'),
        close: view.unmount,
    };
}

test('the menu opens as soon as the mouse is over it, and each click then closes or opens it', async () => {
    const menu = await renderMenu();
    await menu.hover();
    const seen = [menu.isOpen()];
    await act(() => wait(350));
    for (let i = 0; i < 2; i++) {
        await menu.click();
        seen.push(menu.isOpen());
    }
    await menu.close();
    assert.deepEqual(seen, [true, false, true]);
});

test('a click right after the mouse arrives leaves the menu open', async () => {
    const menu = await renderMenu();
    await menu.hover();
    await menu.click();
    const isOpen = menu.isOpen();
    await menu.close();
    assert.equal(isOpen, true);
});

test('a new backend that the robot refuses is seen once pointed at in the menu, not when the menu opens', async () => {
    const seen: string[] = [];
    const view = await render(React.createElement(BackendMenuButton, {
        backend: 'mock', backends: ['mock', 'mujoco'], switchingTo: null, blockedReason: null, onSelect: () => {},
        refused: { robotName: 'Rover', backends: ['mujoco'] }, newBackends: ['mujoco'], onSeen: (backend: string) => seen.push(backend),
    }));
    await act(async () => view.container.querySelector('button')!.click());
    assert.deepEqual(seen, []);
    await act(async () => { [...document.querySelectorAll('.new-label')].at(-1)!.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })); });
    await view.unmount();
    assert.deepEqual(seen, ['mujoco']);
});

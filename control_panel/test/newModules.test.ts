import './withoutMessageChannel.ts';
import { act, render, renderHook } from './react-harness.ts';
import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useNewModules } from '../src/hooks/useNewModules.ts';
import { RobotMenuButton } from '../src/Components/ControlPage/RobotMenuButton.tsx';
import { CommandRail } from '../src/Components/ControlPage/CommandRail.tsx';

const KEY = 'lucy_seen_modules';

/** One visit of the page: the lists of installed modules it gets in turn, then what it shows as new. */
async function visit(lists: string[][], used: string[] = []) {
    const { result, rerender, unmount } = await renderHook(({ installed }) => useNewModules(installed, used), { installed: lists[0] });
    for (const installed of lists.slice(1)) await rerender({ installed });
    const { newModules } = result.current;
    await unmount();
    return newModules;
}

beforeEach(() => localStorage.clear());

test('nothing is new on a first visit', async () => {
    assert.deepEqual(await visit([[], ['marty', 'poses']]), []);
});

test('a module installed since the last list is new, on the next visits too', async () => {
    assert.deepEqual(await visit([['marty'], ['marty', 'rover']]), ['rover']);
    assert.deepEqual(await visit([[], ['marty', 'rover']]), ['rover']);
});

test('a module is no longer new once it is used', async () => {
    await visit([['marty'], ['marty', 'rover']]);
    assert.deepEqual(await visit([['marty', 'rover']], ['rover']), []);
    assert.deepEqual(await visit([['marty', 'rover']]), []);
});

test('a module is no longer new once it is marked as seen', async () => {
    localStorage.setItem(KEY, '["marty"]');
    const { result, unmount } = await renderHook(() => useNewModules(['marty', 'rover'], []), {});
    await act(async () => result.current.markSeen('rover'));
    assert.deepEqual(result.current.newModules, []);
    await unmount();
});

test('a removed module is new again when it comes back', async () => {
    assert.deepEqual(await visit([['marty', 'rover'], ['marty'], ['marty', 'rover']]), ['rover']);
});

test('a corrupt or blocked storage counts as a first visit', async (t) => {
    for (const stored of ['{', '{"marty":true}', '3']) {
        localStorage.setItem(KEY, stored);
        assert.deepEqual(await visit([['marty']]), [], stored);
    }
    const blocked = () => { throw new Error('blocked'); };
    t.mock.method(window.Storage.prototype, 'getItem', blocked);
    t.mock.method(window.Storage.prototype, 'setItem', blocked);
    assert.deepEqual(await visit([['marty'], ['marty', 'rover']]), ['rover']);
});

test('the robot button and the entry of the new robot say that it is new', async () => {
    const view = await render(React.createElement(RobotMenuButton, {
        robotPackage: 'marty', robots: { active: 'marty', available: ['marty', 'rover'], supported: [], names: { marty: 'Marty', rover: 'Rover' } },
        switchingTo: null, blockedReason: null, onSelect: () => {}, onManage: () => {}, newModules: ['rover', 'poses'],
    }));
    const button = view.container.querySelector('button')!;
    assert.equal(button.getAttribute('aria-label'), 'Robot: Marty, new robot in the menu');
    await act(async () => button.click());
    assert.deepEqual([...document.querySelectorAll('.ant-dropdown-menu-item')].map((item) => item.textContent), ['Marty', 'Rover, new']);
    await view.unmount();
});

const pointAt = (element: Element) => act(async () => {
    element.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true }));
    await new Promise((resolve) => setTimeout(resolve, 150));
});

test('a new addon that cannot be used now is seen once pointed at', async () => {
    const seen: string[] = [];
    const items = [{ key: 'stream', icon: null, label: 'Stream', disabled: true, isNew: true, onSeen: () => seen.push('stream') }];
    const view = await render(React.createElement(CommandRail, { orientation: 'vertical', groups: [{ key: 'g', label: 'G', items }] }));
    await pointAt(view.container.querySelector('.rail-slot')!);
    await view.unmount();
    assert.deepEqual(seen, ['stream']);
});

test('a new addon hidden behind MORE puts the dot on MORE', async () => {
    const width = window.innerWidth;
    window.innerWidth = 200;
    const items = ['a', 'b', 'c', 'd', 'e', 'f'].map((key) => ({ key, icon: null, label: key, isNew: key === 'f' }));
    const view = await render(React.createElement(CommandRail, { orientation: 'horizontal', groups: [{ key: 'g', label: 'G', items }] }));
    const dotted = [...view.container.querySelectorAll('.rail-slot:has(.new-dot) .rail-btn')].map((button) => button.getAttribute('aria-label'));
    await view.unmount();
    window.innerWidth = width;
    assert.deepEqual(dotted, ['More, new']);
});

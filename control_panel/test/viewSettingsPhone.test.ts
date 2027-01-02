/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { afterEach, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

globalThis.Event = window.Event;
// jsdom has no WebGL, and three-stdlib asks once whether a context exists: answer before the first test.
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });
const phoneMatchMedia = window.matchMedia;
const desktopMatchMedia = ((query: string) => ({ ...phoneMatchMedia(query), matches: /min-width/.test(query) })) as typeof window.matchMedia;

let unmount = async () => {};
async function openViewer(matchMedia: typeof window.matchMedia, stored: Record<string, string> = {}) {
    localStorage.clear();
    Object.entries(stored).forEach(([key, value]) => localStorage.setItem(key, value));
    window.matchMedia = matchMedia;
    const view = await render(React.createElement(Robot3DViewer));
    unmount = view.unmount;
    fakeRosConnection();
    await describeRobot(ROBOT_URDF);
    return view.container;
}
afterEach(async () => {
    await unmount();
    window.matchMedia = phoneMatchMedia;
});

const settingsButton = () => document.querySelector<HTMLButtonElement>('button[aria-label="View settings"]');
const settings = () => document.querySelector<HTMLElement>('[role="group"][aria-label="View settings"]');
const isOpen = () => settingsButton()?.getAttribute('aria-expanded') === 'true';
const choice = (row: string, name: string) => {
    const label = [...settings()!.querySelectorAll('span')].find((span) => span.textContent === row)!;
    return [...label.parentElement!.querySelectorAll('button')].find((button) => button.textContent === name)!;
};
const orthoSwitch = () => choice('ORTHO', 'ON');
async function openSettings() {
    await act(async () => settingsButton()!.click());
    assert.ok(await waitFor(() => isOpen() && settings() !== null));
}

test('on a phone the 3D view shows one settings button and no mouse help', async () => {
    const container = await openViewer(phoneMatchMedia);
    assert.ok(settingsButton());
    assert.equal(isOpen(), false);
    assert.doesNotMatch(container.textContent!, /HELP|VIEW SETTINGS/);
});

test('on a phone a setting changed from the settings button is applied', async () => {
    await openViewer(phoneMatchMedia);
    await openSettings();
    await act(async () => orthoSwitch().click());
    assert.match(orthoSwitch().className, /\bon\b/);
    assert.equal(localStorage.getItem('lucy_3d_orthographic'), 'true');
    assert.equal(isOpen(), true);
});

test('the joints move with Grab, or with the Gizmo once it is chosen, and the choice is remembered', async () => {
    const isChosen = (name: string) => /\bon\b/.test(choice('MOVE', name).className);
    await openViewer(phoneMatchMedia);
    await openSettings();
    assert.deepEqual([isChosen('GRAB'), isChosen('GIZMO')], [true, false]);
    await act(async () => choice('MOVE', 'GIZMO').click());
    assert.deepEqual([isChosen('GRAB'), isChosen('GIZMO')], [false, true]);
    const stored = { ...localStorage };
    await unmount();
    await openViewer(phoneMatchMedia, stored);
    await openSettings();
    assert.ok(isChosen('GIZMO'));
});

test('on a phone the settings close with a press outside', async () => {
    await openViewer(phoneMatchMedia);
    await openSettings();
    await act(async () => document.body.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true })));
    assert.ok(await waitFor(() => !isOpen()));
});

test('on a phone Escape inside the settings closes them and focuses their button', async () => {
    await openViewer(phoneMatchMedia);
    await openSettings();
    await act(async () => orthoSwitch().dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
    assert.ok(await waitFor(() => !isOpen()));
    assert.equal(document.activeElement, settingsButton());
});

test('on a desktop the mouse help keeps its box, and three dots open the one of the settings', async () => {
    const container = await openViewer(desktopMatchMedia);
    assert.equal(settingsButton(), null);
    assert.match(container.textContent!, /HELP/);
    assert.doesNotMatch(container.textContent!, /VIEW SETTINGS/);
    await act(async () => container.querySelector<HTMLElement>('[aria-label="VIEW SETTINGS"]')!.click());
    assert.match(container.textContent!, /VIEW SETTINGS/);
});

test('on a phone Escape closes the settings without reaching the 3D view, from their button too', async () => {
    await openViewer(phoneMatchMedia);
    const reached: string[] = [];
    const listen = (e: Event) => reached.push((e.target as HTMLElement).tagName);
    window.addEventListener('keydown', listen);
    for (const focused of [orthoSwitch, settingsButton]) {
        await openSettings();
        await act(async () => focused()!.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
        assert.ok(await waitFor(() => !isOpen()));
    }
    assert.deepEqual(reached, []);
    await act(async () => settingsButton()!.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
    window.removeEventListener('keydown', listen);
    assert.deepEqual(reached, ['BUTTON']);
});

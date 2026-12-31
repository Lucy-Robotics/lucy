/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, wait } from './react-harness.ts';
import { afterEach, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { JointControl } from '../src/Components/ControlPage/JointControl.tsx';
import { SettingsModal } from '../src/Components/SettingsModal.tsx';
import type { JointControlState } from '../src/Constants/robotTypes.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { ThemeProvider } from '../src/contexts/ThemeContext.tsx';
import { ARROW_STEP_SETTING, MAX_ARROW_STEP } from '../src/Utils/arrowStep.ts';

const jsdomEvent = (window as unknown as { Event: typeof Event }).Event;
Object.assign(globalThis, { Event: jsdomEvent });

const elbow: JointControlState = {
    name: 'elbow', currentValue: 0, targetValue: 0, minValue: -3, maxValue: 3, type: 'revolute', category: 'Arm',
};

const typeIn = (box: HTMLInputElement, text: string) => act(async () => {
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(box, text);
    box.dispatchEvent(new jsdomEvent('input', { bubbles: true }));
});

async function angleAfterArrow({ key = 'ArrowRight', heldMs = 0, showDegrees = true, currentValue = 0 } = {}) {
    const sent: number[] = [];
    const joint = { ...elbow, currentValue };
    const view = await render(React.createElement(JointControl, { joint, onValueChange: (_: string, value: number) => sent.push(value), showDegrees }));
    const send = (type: string, at: number, repeat = false) => act(async () => {
        const event = new window.KeyboardEvent(type, { key, bubbles: true, repeat });
        Object.defineProperty(event, 'timeStamp', { value: 1000 + at });
        view.container.querySelector('.ant-slider-handle')!.dispatchEvent(event);
    });
    await send('keydown', 0);
    if (heldMs) await send('keydown', heldMs, true);
    await send('keyup', heldMs);
    await act(async () => wait(5));
    await view.unmount();
    assert.equal(sent.length, 1);
    return showDegrees ? Number((sent[0]! * 180 / Math.PI).toFixed(6)) : sent[0];
}

afterEach(() => localStorage.removeItem(ARROW_STEP_SETTING));

test('without a valid stored step, one arrow press moves by the finest step', async () => {
    for (const stored of [null, '', 'fast', 'NaN', '0', '-5', '0.05', '5.1', 'Infinity']) {
        if (stored === null) localStorage.removeItem(ARROW_STEP_SETTING);
        else localStorage.setItem(ARROW_STEP_SETTING, stored);
        assert.equal(await angleAfterArrow(), 0.1, `stored: ${stored}`);
        assert.equal(await angleAfterArrow({ showDegrees: false }), 0.001, `stored: ${stored}, in radians`);
    }
});

test('one arrow press moves by the chosen degrees, both ways, in radians too, and stops on the limit', async () => {
    localStorage.setItem(ARROW_STEP_SETTING, '5');
    assert.equal(await angleAfterArrow(), 5);
    assert.equal(await angleAfterArrow({ key: 'ArrowLeft' }), -5);
    assert.equal(await angleAfterArrow({ showDegrees: false }), 0.087);
    assert.equal(await angleAfterArrow({ showDegrees: false, currentValue: 2.99 }), 3);
});

test('a held arrow is as fast with the largest step as with the default one', async () => {
    const heldTimes = [400, 1400, 3000, 6400, 7400];
    const anglesFrom = async (step: number) => {
        localStorage.setItem(ARROW_STEP_SETTING, String(step));
        const angles: number[] = [];
        for (const heldMs of heldTimes) angles.push((await angleAfterArrow({ heldMs, currentValue: -2.5 }))!);
        return angles;
    };
    const usual = await anglesFrom(0.1);
    const largest = await anglesFrom(MAX_ARROW_STEP);
    assert.deepEqual(largest.map((angle, i) => (angle - usual[i]!).toFixed(1)), heldTimes.map(() => '4.9'));
    assert.ok(largest[4]! - largest[3]! <= 40.1, `${largest[4]! - largest[3]!}° in the fastest second`);
});

test('the angle box keeps its precision with a large arrow step', async () => {
    localStorage.setItem(ARROW_STEP_SETTING, '5');
    const sent: number[] = [];
    const view = await render(React.createElement(JointControl, { joint: elbow, onValueChange: (_: string, value: number) => sent.push(value) }));
    await typeIn(view.container.querySelector('.ant-input-number-input')!, '12.3');
    await view.unmount();
    assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(6)), ['12.300000']);
});

test('the settings window keeps the arrow step, never above its limit', async () => {
    fakeRosConnection();
    const view = await render(React.createElement(PaginatedCategoriesProvider, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(ThemeProvider, null, React.createElement(SettingsModal, { visible: true, onClose: () => {} })))));
    const box = document.querySelector<HTMLInputElement>('[aria-label="Arrow key step"]')!;
    assert.equal(box.value, '0.1');
    await typeIn(box, '2.5');
    assert.equal(localStorage.getItem(ARROW_STEP_SETTING), '2.5');
    await act(async () => box.focus());
    await typeIn(box, '50');
    await act(async () => box.blur());
    assert.equal(box.value, '5.0');
    assert.equal(localStorage.getItem(ARROW_STEP_SETTING), '5');
    await view.unmount();
});

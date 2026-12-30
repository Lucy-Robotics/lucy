/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { JointControlState } from '../src/Constants/robotTypes.ts';
import { JointControl } from '../src/Components/ControlPage/JointControl.tsx';
import { ToggleSwitch } from '../src/Components/ToggleSwitch.tsx';
import { MovableModal } from '../src/Components/MovableModal.tsx';

const jaw: JointControlState = {
    name: 'jaw', currentValue: 1.2, targetValue: 1.2, actualValue: 1.0,
    minValue: 0.4, maxValue: 2.6, type: 'revolute', category: 'Head', restValue: 1.6,
};

test('a joint card draws its slider from the min end', async () => {
    const view = await render(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true }));
    try {
        const handle = view.container.querySelector('.ant-slider-handle') as HTMLElement;
        assert.ok(handle.style.left);
    } finally {
        await view.unmount();
    }
});

async function hoverSlider(props: Partial<React.ComponentProps<typeof JointControl>>, clientX: number, init: MouseEventInit = {}) {
    const view = await render(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true, ...props }));
    const slider = view.container.querySelector('.ant-slider') as HTMLElement;
    for (let el = slider; el !== view.container; el = el.parentElement!) {
        el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 12 }) as DOMRect;
    }
    const move = (target: Element, x: number, more: MouseEventInit = {}) => act(async () => {
        target.dispatchEvent(new window.MouseEvent('mousemove', { bubbles: true, clientX: x, clientY: 6, ...more }));
    });
    await move(slider, clientX, init);
    const shown = () => view.container.querySelector('.slider-hover-value') as HTMLElement | null;
    return { view, slider, move, shown };
}

test('hovering a joint slider shows the angle under the cursor, to a tenth of a degree', async () => {
    const symmetric = { ...jaw, currentValue: 0, minValue: -1.9, maxValue: 1.9 };
    const { view, slider, move, shown } = await hoverSlider({ joint: symmetric }, 150);
    try {
        assert.equal(shown()?.style.getPropertyValue('--from'), '50cqw', 'the light part starts at the handle');
        assert.equal(shown()?.style.getPropertyValue('--to'), '75cqw', 'and ends under the cursor');
        assert.equal(shown()?.textContent, '54.4°');
        await move(slider, 100);
        assert.equal(shown()?.textContent, '0.0°');
        await move(slider, 500);
        assert.equal(shown()?.textContent, '108.9°', 'past the end it stays on the limit');
        await move(slider, 150, { clientY: 25 });
        assert.equal(shown(), null, 'the markers under the rail keep their own tooltip');
        await move(slider, 150);
        await move(slider, 150, { buttons: 1 });
        assert.equal(shown(), null, 'a drag shows the value of the handle instead');
        await move(slider, 150);
        await move(slider.querySelector('.ant-slider-handle')!, 150);
        assert.equal(shown(), null, 'the handle has its own tooltip');
    } finally {
        await view.unmount();
    }
});

test('a slider step just under zero shows no minus sign', async () => {
    // Steps of 0.1 from -108.84: the one nearest to the middle is -0.04.
    const joint = { ...jaw, currentValue: 50, minValue: -108.84, maxValue: 108.84, valueInActuatorDegrees: true };
    const { view, shown } = await hoverSlider({ joint }, 100);
    try {
        assert.equal(shown()?.textContent, '0.0°');
    } finally {
        await view.unmount();
    }
});

test('the angle shown on hover is the one a click there sends', async () => {
    const ranges = [[-103.89, 96.11], [-103.85, 96.2], [0.4, 10.05]];
    for (const [minValue, maxValue] of ranges) {
        const sent: number[] = [];
        const joint = { ...jaw, currentValue: 5, minValue, maxValue, valueInActuatorDegrees: true };
        const { view, slider, move, shown } = await hoverSlider({ joint, onValueChange: (_name, value) => sent.push(value) }, 0);
        try {
            for (const x of [2.642, 31.37, 77.7, 120.06, 163.33, 199.93, 200]) {
                await move(slider, x);
                const hovered = shown()?.textContent;
                await act(async () => { slider.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true, clientX: x, clientY: 6 })); });
                await act(async () => { document.dispatchEvent(new window.MouseEvent('mouseup', { bubbles: true })); });
                assert.equal(hovered, `${sent.pop()?.toFixed(1)}°`, `at ${x} px of 200, from ${minValue} to ${maxValue}`);
            }
        } finally {
            await view.unmount();
        }
    }
});

test('the default marker and the slider write the same angle the same way', async () => {
    const joint = { ...jaw, currentValue: 0, minValue: 0, maxValue: 100, restValue: 50, actualValue: 50, valueInActuatorDegrees: true };
    const { view, shown } = await hoverSlider({ joint }, 100);
    try {
        const markers = [...view.container.querySelectorAll('[role=img][aria-label]')].map((marker) => marker.getAttribute('aria-label')!);
        assert.equal(markers.filter((label) => label.includes(`: ${shown()!.textContent}.`)).length, 2, markers.join('\n'));
    } finally {
        await view.unmount();
    }
});

test('a slider in radians shows radians, and a read-only slider shows nothing on hover', async () => {
    const radians = await hoverSlider({ showDegrees: false }, 100);
    assert.equal(radians.shown()?.textContent, '1.500 rad');
    await radians.view.unmount();
    const readOnly = await hoverSlider({ disabled: true }, 100);
    assert.equal(readOnly.shown(), null);
    await readOnly.view.unmount();
});

test('a disabled toggle switch ignores clicks on both sides', async () => {
    const toggles: boolean[] = [];
    const view = await render(React.createElement(ToggleSwitch, {
        isOn: true, onToggle: (next: boolean) => toggles.push(next), title: 'Sliders', textOn: 'URDF', textOff: 'SERVO', disabled: true,
    }));
    try {
        const buttons = [...view.container.querySelectorAll('button')];
        assert.equal(buttons.length, 2);
        assert.ok(buttons.every((b) => b.disabled));
        await act(async () => buttons.forEach((b) => b.click()));
        assert.deepEqual(toggles, []);
    } finally {
        await view.unmount();
    }
});

test('an enabled toggle switch reports the side that was clicked', async () => {
    const toggles: boolean[] = [];
    const view = await render(React.createElement(ToggleSwitch, {
        isOn: true, onToggle: (next: boolean) => toggles.push(next), title: 'Sliders', textOn: 'URDF', textOff: 'SERVO',
    }));
    try {
        const [off, on] = [...view.container.querySelectorAll('button')];
        await act(async () => { off.click(); on.click(); });
        assert.deepEqual(toggles, [false, true]);
    } finally {
        await view.unmount();
    }
});

test('dragging or resizing a modal does not start a text selection in its selectable body', async () => {
    const view = await render(React.createElement(MovableModal, {
        modalName: 'drag-test', isVisible: true, onClose: () => {}, header: 'POSES', children: 'body text',
    }));
    try {
        const header = view.container.querySelector('.lucy-movable-modal-header') as HTMLElement;
        const resizeHandle = header.parentElement!.lastElementChild as HTMLElement;
        for (const target of [header, resizeHandle]) {
            const down = new window.MouseEvent('mousedown', { bubbles: true, cancelable: true, clientX: 10, clientY: 10 });
            await act(async () => { target.dispatchEvent(down); });
            await act(async () => { window.dispatchEvent(new window.MouseEvent('mouseup')); });
            assert.ok(down.defaultPrevented);
        }
    } finally {
        await view.unmount();
    }
});

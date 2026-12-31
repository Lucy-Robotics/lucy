/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { JointControlState } from '../src/Constants/robotTypes.ts';
import { JointCategory } from '../src/Components/ControlPage/JointCategory.tsx';
import { JointControl } from '../src/Components/ControlPage/JointControl.tsx';
import { createJointMoveStore, JointMoveContext } from '../src/hooks/useJointMove.ts';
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

async function hoverSlider(props: { onValueChange?: (name: string, value: number) => void; disabled?: boolean; joint?: JointControlState; showDegrees?: boolean }, clientX: number, init: MouseEventInit = {}) {
    const view = await render(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true, ...props }));
    const slider = view.container.querySelector('.ant-slider') as HTMLElement;
    for (let el = slider; el !== view.container; el = el.parentElement!) {
        el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 12 }) as DOMRect;
    }
    const mouse = (type: string, target: Element, x: number, more: MouseEventInit = {}) => act(async () => {
        target.dispatchEvent(new window.MouseEvent(type, { bubbles: true, clientX: x, clientY: 6, ...more }));
    });
    const move = (target: Element, x: number, more: MouseEventInit = {}) => mouse('mousemove', target, x, more);
    const press = (target: Element, x: number) => mouse('mousedown', target, x, { buttons: 1 });
    const release = () => mouse('mouseup', document.body, 0);
    await move(slider, clientX, init);
    const shown = () => view.container.querySelector('.slider-hover-value:not(.joint-rest-value > *)') as HTMLElement | null;
    return { view, slider, move, press, release, shown };
}

test('hovering a joint slider shows the angle under the cursor, to a tenth of a degree', async () => {
    const symmetric = { ...jaw, currentValue: -0.95, minValue: -1.9, maxValue: 1.9 };
    const { view, slider, move, shown } = await hoverSlider({ joint: symmetric }, 150);
    try {
        assert.equal(Math.round(parseFloat(shown()!.style.getPropertyValue('--from'))), 25, 'the light part starts at the handle');
        assert.equal(shown()?.style.getPropertyValue('--to'), '75cqw', 'and ends under the cursor');
        assert.equal(shown()?.textContent, '54.5°');
        assert.ok(!shown()!.classList.contains('slider-hover-back'), 'right of the handle, the full light');
        await move(slider, 20);
        assert.ok(shown()!.classList.contains('slider-hover-back'), 'left of the handle, a weaker light');
        await move(slider, 100);
        assert.equal(shown()?.textContent, '0.0°');
        await move(slider, 99.99);
        assert.equal(shown()?.textContent, '0.0°', 'no minus sign on zero');
        await move(slider, 500);
        assert.equal(shown()?.textContent, '108.9°', 'past the end it stays on the limit');
        await move(slider.parentElement!, 150);
        assert.equal(shown(), null, 'the markers under the rail keep their own tooltip');
        await move(slider, 150);
        await move(slider.querySelector('.ant-slider-handle')!, 60);
        assert.equal(shown()?.textContent, '-54.4°', 'on the handle, its own value');
        assert.equal(Math.round(parseFloat(shown()!.style.getPropertyValue('--to'))), 25, 'and its place');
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

test('a slider in radians shows radians, and a read-only slider shows nothing on hover', async () => {
    const radians = await hoverSlider({ showDegrees: false }, 100);
    assert.equal(radians.shown()?.textContent, '1.500 rad');
    assert.ok(radians.view.container.querySelector('[aria-label^="Actual: 1.000 rad."]'), 'the actual value is written the same way');
    await radians.view.unmount();
    const readOnly = await hoverSlider({ disabled: true }, 100);
    assert.equal(readOnly.shown(), null);
    await readOnly.view.unmount();
});

test('the same bubble stays from the hover to the release, and follows the handle', async () => {
    const { view, slider, move, press, release, shown } = await hoverSlider({ joint: { ...jaw, currentValue: 0, restValue: 0.95, minValue: -1.9, maxValue: 1.9 } }, 50);
    const handle = () => slider.querySelector('.ant-slider-handle') as HTMLElement;
    const follows = (step: string) => {
        assert.ok(shown() === bubble, `${step}: the bubble was closed and opened again`);
        assert.equal(parseFloat(shown()!.style.getPropertyValue('--to')).toFixed(3), parseFloat(handle().style.left).toFixed(3), `${step}: above the handle`);
        assert.equal(document.querySelectorAll('.ant-tooltip').length, 0, `${step}: no other bubble`);
    };
    const bubble = shown();
    try {
        for (const [x, text] of [[50, '-54.4°'], [150, '54.4°']] as const) {
            await move(slider, x);
            await press(slider, x);
            follows('press');
            assert.equal(shown()?.textContent, text);
            await move(slider, x + 20, { buttons: 1 });
            follows('drag');
            await release();
            follows('release');
        }
        await press(handle(), 170);
        follows('press on the handle');
        await release();
        follows('release of the handle');
    } finally {
        await view.unmount();
    }
});

test('the rest mark says Default in the only bubble of the slider', async () => {
    const symmetric = { ...jaw, currentValue: 1, restValue: 0, minValue: -1.9, maxValue: 1.9 };
    const { view, slider, move, shown } = await hoverSlider({ joint: symmetric }, 104);
    const tooltips = () => [...document.querySelectorAll('.ant-tooltip:not(.ant-tooltip-hidden)')];
    try {
        assert.equal(shown()?.textContent, 'Default: 0.0°');
        assert.equal(shown()?.style.getPropertyValue('--to'), '50cqw', 'on the mark, not under the cursor');
        await act(async () => { (slider.querySelector('.ant-slider-handle') as HTMLElement).focus(); });
        assert.deepEqual(tooltips(), [], 'a focused handle does not add its own bubble');
        await move(slider, 120);
        assert.equal(shown()?.textContent, '21.8°');
        assert.deepEqual(tooltips(), []);
    } finally {
        await view.unmount();
    }
});

/** The slider follows the arrow keys once their events are over. */
const wait = () => act(async () => { await new Promise((done) => setTimeout(done, 5)); });

const uneven = { ...jaw, currentValue: 0.4, restValue: 0.1, minValue: -0.523, maxValue: 0.611 };
const markX = (0.1 + 0.523) / 1.134 * 200;

test('a click on the rest mark sets exactly the default value, a drag from it moves on', async () => {
    const sent: number[] = [];
    const { view, slider, move, press, release } = await hoverSlider({ joint: uneven, onValueChange: (_, value) => sent.push(value) }, markX + 4);
    try {
        await press(slider, markX + 4);
        await move(slider, markX + 3, { buttons: 1 });
        await release();
        assert.deepEqual(sent, [0.1]);
        await press(slider, markX + 4);
        await move(slider, markX + 40, { buttons: 1 });
        await release();
        assert.ok(sent[1]! > 0.2, `the drag left the mark: ${sent[1]}`);
        assert.equal(sent.length, 2, 'one value for one release');
    } finally {
        await view.unmount();
    }
});

test('a click anywhere on the rest mark sends the default that its bubble says', async () => {
    const joint = { ...jaw, currentValue: 1, restValue: 0, minValue: -103.9 * Math.PI / 180, maxValue: 95.1 * Math.PI / 180 };
    // The mark is at 104.42 px of 200, and 6 px wide on each side.
    for (const x of [98.43, 98.5, 100, 110.35, 110.41]) {
        const sent: number[] = [];
        const { view, slider, press, release, shown } = await hoverSlider({ joint, onValueChange: (_, value) => sent.push(value) }, x);
        try {
            assert.equal(shown()?.textContent, 'Default: 0.0°', `at ${x} px`);
            await press(slider, x);
            await release();
            assert.deepEqual(sent, [0], `at ${x} px`);
        } finally {
            await view.unmount();
        }
    }
});

test('emptying the number box sends nothing, and leaving it shows the angle again', async () => {
    const sent: number[] = [];
    const view = await render(React.createElement(JointControl, { joint: { ...jaw, currentValue: 0.8 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true }));
    const box = view.container.querySelector('.ant-input-number-input') as HTMLInputElement;
    const type = (text: string) => act(async () => {
        Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(box, text);
        box.dispatchEvent(new window.Event('input', { bubbles: true }));
    });
    try {
        await act(async () => box.focus());
        await type('');
        assert.deepEqual(sent, []);
        await act(async () => box.blur());
        assert.equal(box.value, '45.8');
        await act(async () => box.focus());
        await type('');
        await type('50');
        assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(1)), ['50.0']);
    } finally {
        await view.unmount();
    }
});

test('losing the control during a press on the rest mark leaves the number box exact', async () => {
    for (const currentValue of [0.4, 0]) {
        const sent: number[] = [];
        const joint = { ...jaw, currentValue, restValue: 0, minValue: -1.9, maxValue: 1.9 };
        const onValueChange = (_: string, value: number) => sent.push(value);
        const { view, slider, press, release } = await hoverSlider({ joint, onValueChange }, 100);
        const show = (disabled: boolean) => view.rerender(React.createElement(JointControl, { joint, onValueChange, showDegrees: true, disabled }));
        try {
            await press(slider, 100);
            await show(true);
            await release();
            await show(false);
            sent.length = 0;
            const box = view.container.querySelector('.ant-input-number-input') as HTMLInputElement;
            await act(async () => {
                Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(box, '5');
                box.dispatchEvent(new window.Event('input', { bubbles: true }));
            });
            assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(1)), ['5.0'], `pressed with the joint at ${currentValue} rad`);
        } finally {
            await view.unmount();
        }
    }
});

test('the bubble stays above the handle when the joint is past its limit', async () => {
    for (const currentValue of [1.2, -1.2]) {
        const { view, slider, move, shown } = await hoverSlider({ joint: { ...jaw, currentValue, minValue: -1, maxValue: 1 } }, 100);
        try {
            const handle = slider.querySelector('.ant-slider-handle') as HTMLElement;
            assert.equal(parseFloat(shown()!.style.getPropertyValue('--from')), parseFloat(handle.style.left), 'the light part starts at the handle');
            await move(handle, 100);
            assert.equal(parseFloat(shown()!.style.getPropertyValue('--to')), parseFloat(handle.style.left));
            assert.equal(shown()!.textContent, currentValue > 0 ? '68.8°' : '-68.8°', 'with the real angle');
        } finally {
            await view.unmount();
        }
    }
});

test('grabbing the handle off its center does not move the joint, then the handle follows the mouse', async () => {
    const sent: number[] = [];
    const { view, slider, move, press, release } = await hoverSlider({ joint: uneven, onValueChange: (_, value) => sent.push(value) }, 20);
    const handle = () => slider.querySelector('.ant-slider-handle') as HTMLElement;
    const place = () => parseFloat(handle().style.left);
    try {
        const start = place();
        await press(handle(), start * 2 + 9);
        assert.equal(place(), start);
        await release();
        assert.ok(sent.every((value) => value === 0.4), 'the exact value, not its rounding');
        await press(handle(), start * 2 + 9);
        await move(slider, start * 2 + 9 - 50, { buttons: 1 });
        assert.ok(Math.abs(place() - (start - 25)) < 0.1, '50 px of 200 are 25 %');
        await release();
    } finally {
        await view.unmount();
    }
});

test('a joint slider moves by tenths of a degree, and its ends are the exact limits', async () => {
    const sent: number[] = [];
    const degrees = (rad: number) => rad * 180 / Math.PI;
    const wide = { ...jaw, currentValue: 0.4, restValue: 0.1, minValue: -1.9, maxValue: 1.27 };
    const { view, slider, move, press, release, shown } = await hoverSlider({ joint: wide, onValueChange: (_, value) => sent.push(value) }, 57);
    const box = () => view.container.querySelector('.ant-input-number-input') as HTMLInputElement;
    const click = async (clientX: number) => {
        await move(slider, clientX);
        await press(slider, clientX);
        await release();
        return sent.at(-1)!;
    };
    const pressArrowRight = async () => {
        for (const type of ['keydown', 'keyup']) {
            await act(async () => {
                slider.querySelector('.ant-slider-handle')!.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
            });
        }
    };
    try {
        for (const x of [57, 83, 171]) {
            await move(slider, x);
            const bubble = shown()?.textContent;
            const value = degrees(await click(x));
            assert.equal(`${value.toFixed(1)}°`, bubble, 'the click sends what the bubble said');
            assert.ok(Math.abs(value * 10 - Math.round(value * 10)) < 1e-9, `a multiple of 0.1°: ${value}`);
            assert.equal(`${box().value}°`, bubble, 'and the box says it too');
        }
        const before = degrees(sent.at(-1)!);
        await pressArrowRight();
        await wait();
        assert.equal((degrees(sent.at(-1)!) - before).toFixed(6), '0.100000', 'an arrow key moves by 0.1°');
        assert.equal(await click(200), 1.27);
        assert.equal(await click(0), -1.9);
        assert.ok(sent.every((value) => value >= -1.9 && value <= 1.27));
    } finally {
        await view.unmount();
    }
});

test('a held arrow key speeds up with the time, whatever its repeat rate, and stops with the key, the focus or the control', async () => {
    const wide = { ...jaw, currentValue: 0, minValue: -1.9, maxValue: 1.27 };
    const sent: number[] = [];
    const props = { joint: wide, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true };
    const view = await render(React.createElement(JointControl, props));
    const handle = () => view.container.querySelector('.ant-slider-handle') as HTMLElement;
    const shown = () => Number((view.container.querySelector('.ant-input-number-input') as HTMLInputElement).value);
    const key = (type: string, at: number, isRepeat = false) => act(async () => {
        const event = new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true, repeat: isRepeat });
        Object.defineProperty(event, 'timeStamp', { value: 1000 + at });
        handle().dispatchEvent(event);
    });
    const repeat = async (ms: number, every: number) => { for (let at = 0; at <= ms; at += every) await key('keydown', at, at > 0); };
    const hold = async (ms: number, every: number) => { await repeat(ms, every); await wait(); };
    try {
        await hold(4000, 100);
        const slowRepeat = shown();
        assert.ok(slowRepeat > 5 && slowRepeat < 15, `it went faster than one step for each repeat: ${slowRepeat}`);
        await act(async () => handle().dispatchEvent(new window.FocusEvent('focusout', { bubbles: true })));
        assert.equal(shown(), 0, 'without the focus nothing is sent');
        await hold(4000, 25);
        assert.equal(shown(), slowRepeat);
        await view.rerender(React.createElement(JointControl, { ...props, disabled: true }));
        await view.rerender(React.createElement(JointControl, props));
        assert.equal(shown(), 0, 'nor without the control');
        assert.deepEqual(sent, []);
        await repeat(4000, 25);
        await view.rerender(React.createElement(JointControl, { ...props, disabled: true }));
        await view.rerender(React.createElement(JointControl, props));
        await wait();
        assert.equal(shown(), 0, 'a move that still waits goes away with the control');
        await repeat(8000, 50);
        await key('keyup', 8000);
        await wait();
        assert.deepEqual(sent, [1.27], 'it stops on the exact limit');
        await view.rerender(React.createElement(JointControl, { ...props, joint: { ...wide, currentValue: 0.5 } }));
        await key('keydown', 9000);
        await key('keyup', 9010);
        await wait();
        assert.equal((sent[1]! * 180 / Math.PI).toFixed(6), '28.700000', 'the next press is one step again');
        await view.rerender(React.createElement(JointControl, { ...props, joint: { ...wide, currentValue: 0.6 } }));
        await key('keydown', 10000);
        await key('keydown', 15000);
        await key('keyup', 15010);
        await wait();
        assert.equal((sent[2]! * 180 / Math.PI).toFixed(6), '34.600000', 'macOS sends no keyup after Cmd + arrow: the next press is still one step');
    } finally {
        await view.unmount();
    }
});

test('Cmd, Ctrl or Alt with an arrow key stays a browser shortcut and never moves the joint', async () => {
    const sent: number[] = [];
    const view = await render(React.createElement(JointControl, { joint: { ...jaw, currentValue: 0.5 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true }));
    const handle = view.container.querySelector('.ant-slider-handle')!;
    const shown = () => (view.container.querySelector('.ant-input-number-input') as HTMLInputElement).value;
    const before = shown();
    try {
        for (const modifier of ['metaKey', 'ctrlKey', 'altKey']) {
            let isLeftToBrowser = false;
            for (const type of ['keydown', 'keyup']) {
                await act(async () => {
                    const isAllowed = handle.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowLeft', keyCode: 37, which: 37, bubbles: true, cancelable: true, [modifier]: true }));
                    if (type === 'keydown') isLeftToBrowser = isAllowed;
                });
            }
            assert.ok(isLeftToBrowser, modifier);
        }
        assert.equal(shown(), before);
        assert.deepEqual(sent, []);
    } finally {
        await view.unmount();
    }
});

test('a click after an arrow key pressed at the limit goes where it points', async () => {
    const sent: number[] = [];
    const { view, slider, move, press, release } = await hoverSlider({ joint: { ...jaw, currentValue: 1.9, minValue: -1.9, maxValue: 1.9 }, onValueChange: (_, value) => sent.push(value) }, 150);
    try {
        for (const type of ['keydown', 'keyup']) {
            await act(async () => {
                slider.querySelector('.ant-slider-handle')!.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
            });
        }
        await wait();
        assert.deepEqual(sent, [], 'the joint is at its limit already');
        await move(slider, 150);
        await act(async () => { slider.dispatchEvent(new window.Event('pointerdown', { bubbles: true })); });
        await press(slider, 150);
        await release();
        assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(1)), ['54.5']);
    } finally {
        await view.unmount();
    }
});

test('a press beside the slider while an arrow key is held gives up the move, for the ghost too', async () => {
    const store = createJointMoveStore();
    const sent: number[] = [];
    const view = await render(React.createElement(JointMoveContext.Provider, { value: store },
        React.createElement(JointControl, { joint: { ...jaw, currentValue: 0.5 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true })));
    const handle = () => view.container.querySelector('.ant-slider-handle')!;
    const shown = () => (view.container.querySelector('.ant-input-number-input') as HTMLInputElement).value;
    const before = shown();
    const fire = (target: Element, event: Event) => act(async () => { target.dispatchEvent(event); });
    try {
        await fire(handle(), new window.KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
        await wait();
        assert.notEqual(shown(), before);
        await fire(view.container.querySelector('[aria-label^="Actual:"]')!, new window.Event('pointerdown', { bubbles: true }));
        await fire(handle(), new window.FocusEvent('focusout', { bubbles: true }));
        await wait();
        assert.equal(shown(), before);
        assert.equal(store.get(), null, 'the ghost goes back to the joint');
        assert.deepEqual(sent, []);
    } finally {
        await view.unmount();
    }
});

test('an arrow key already down when the slider gets the focus, to drive the robot, does not move the joint', async () => {
    const moves: number[] = [];
    const sent: number[] = [];
    const store = { get: () => null, move: (_: string, value: number) => moves.push(value), release: () => {}, subscribe: () => () => {} };
    const view = await render(React.createElement(JointMoveContext.Provider, { value: store },
        React.createElement(JointControl, { joint: { ...jaw, currentValue: 0.5 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true })));
    const key = (type: string, repeat = false) => act(async () => {
        view.container.querySelector('.ant-slider-handle')!.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', bubbles: true, repeat }));
    });
    try {
        await key('keydown', true);
        await key('keydown', true);
        await key('keyup');
        await wait();
        assert.deepEqual([moves, sent], [[], []]);
        await key('keydown');
        await key('keyup');
        await wait();
        assert.equal(sent.length, 1, 'a new press moves it');
    } finally {
        await view.unmount();
    }
});

test('the arrow keys that come together move the joint once, and each press counts', async () => {
    const moves: number[] = [];
    const sent: number[] = [];
    const store = { get: () => null, move: (_: string, value: number) => moves.push(value), release: () => {}, subscribe: () => () => {} };
    const view = await render(React.createElement(JointMoveContext.Provider, { value: store },
        React.createElement(JointControl, { joint: { ...jaw, currentValue: 0.5 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true })));
    const handle = view.container.querySelector('.ant-slider-handle')!;
    const key = (type: string, isRepeat = false) => handle.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true, repeat: isRepeat }));
    const degrees = () => sent.map((value) => (value * 180 / Math.PI).toFixed(1));
    try {
        await act(async () => {
            for (let i = 0; i < 100; i++) { key('keydown'); key('keyup'); }
            assert.equal(moves.length, 0, 'an update in each key event turns a slow page black');
        });
        await wait();
        assert.equal(moves.length, 1);
        assert.deepEqual(degrees(), ['38.6'], '100 steps from 28.6°');
        await act(async () => { key('keydown'); for (let i = 0; i < 30; i++) key('keydown', true); });
        await wait();
        assert.equal(moves.length, 2);
        assert.equal(sent.length, 1, 'nothing is sent before the key is let go');
    } finally {
        await view.unmount();
    }
});

test('the bubble of the handle shows while an arrow key is held, and never stays because of the focus', async () => {
    const view = await render(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true }));
    const handle = () => view.container.querySelector('.ant-slider-handle') as HTMLElement;
    const bubble = () => view.container.querySelector('.slider-hover-value:not(.joint-rest-value > *)');
    const key = (type: string) => act(async () => {
        handle().dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
    });
    try {
        await act(async () => handle().focus());
        assert.ok(document.activeElement === handle());
        assert.ok(bubble() === null, 'the window giving the focus back shows nothing');
        await key('keydown');
        await wait();
        assert.equal(bubble()?.textContent, '68.9°');
        await key('keyup');
        assert.ok(await waitFor(() => bubble() === null), 'letting go hides it, though the handle keeps the focus');
        assert.ok(document.activeElement === handle());
        await key('keydown');
        await wait();
        await view.rerender(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true, disabled: true }));
        await view.rerender(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, showDegrees: true }));
        assert.ok(await waitFor(() => bubble() === null), 'losing control while a key is held hides it for good');
    } finally {
        await view.unmount();
    }
});

test('the reset button says the default it goes back to, above the mark and to a screen reader', async () => {
    for (const [showDegrees, text] of [[true, '91.7°'], [false, '1.600 rad']] as const) {
        const view = await render(React.createElement(JointControl, { joint: jaw, onValueChange: () => {}, onReset: () => {}, showDegrees }));
        try {
            const button = view.container.querySelector('.joint-reset') as HTMLElement;
            assert.equal(button.title, '');
            assert.equal(button.getAttribute('aria-label'), `Reset jaw to default: ${text}`);
            await act(async () => { button.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })); });
            await act(async () => { await new Promise((done) => setTimeout(done, 200)); });
            assert.ok(document.querySelector('.ant-tooltip:not(.ant-tooltip-hidden)') === null, 'the button has no tooltip of its own');
            assert.equal(view.container.querySelector('.joint-rest-value')?.textContent, `Default: ${text}`, 'the angle is above the mark');
        } finally {
            await view.unmount();
        }
    }
});

test('the reset button of a joint category says that it resets them all', async () => {
    const reset: string[] = [];
    const view = await render(React.createElement(JointCategory, {
        category: 'Head', joints: [jaw], onJointValueChange: () => {}, onResetCategory: (category: string) => reset.push(category), onResetJoint: () => {}, showDegrees: true,
    }));
    try {
        const button = [...view.container.querySelectorAll('button')].find((b) => b.textContent === 'Reset all')!;
        await act(async () => button.click());
        assert.deepEqual(reset, ['Head']);
    } finally {
        await view.unmount();
    }
});

test('an arrow key pressed at the limit is over: once the joint is moved elsewhere, the next press is one step from there', async () => {
    const sent: number[] = [];
    const props = { joint: { ...jaw, currentValue: 1.9, minValue: -1.9, maxValue: 1.9 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true };
    const view = await render(React.createElement(JointControl, props));
    const press = async () => {
        for (const type of ['keydown', 'keyup']) {
            await act(async () => {
                view.container.querySelector('.ant-slider-handle')!.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
            });
        }
        await wait();
    };
    try {
        await press();
        await view.rerender(React.createElement(JointControl, { ...props, joint: { ...props.joint, currentValue: 0 } }));
        await press();
        assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(1)), ['0.1']);
    } finally {
        await view.unmount();
    }
});

test('an arrow key held at the limit while the joint is moved elsewhere leaves nothing: the next press is one step from there', async () => {
    for (const isLetGoFirst of [true, false]) {
        const sent: number[] = [];
        const props = { joint: { ...jaw, currentValue: 1.9, minValue: -1.9, maxValue: 1.9 }, onValueChange: (_: string, value: number) => sent.push(value), showDegrees: true };
        const view = await render(React.createElement(JointControl, props));
        const key = async (type: string, name: string) => {
            await act(async () => {
                view.container.querySelector('.ant-slider-handle')!.dispatchEvent(new window.KeyboardEvent(type, { key: name, bubbles: true }));
            });
            await wait();
        };
        try {
            await key('keydown', 'ArrowRight');
            await view.rerender(React.createElement(JointControl, { ...props, joint: { ...props.joint, currentValue: 0 } }));
            if (isLetGoFirst) await key('keyup', 'ArrowRight');
            await key('keydown', 'ArrowLeft');
            await key('keyup', 'ArrowLeft');
            assert.deepEqual(sent.map((value) => (value * 180 / Math.PI).toFixed(1)), ['-0.1'], isLetGoFirst ? 'after letting go' : 'while still held');
        } finally {
            await view.unmount();
        }
    }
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

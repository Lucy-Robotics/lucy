import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { GamepadStatusIcon } from '../GamepadStatusIcon.tsx';

const icon = (view: { container: HTMLElement }) => view.container.querySelector('button')!;
const colour = (view: { container: HTMLElement }) => view.container.querySelector<HTMLElement>('.anticon')!.style.color;

function fakeHid() {
    const asked: unknown[] = [];
    const hid = Object.assign(new EventTarget(), { getDevices: async () => [], requestDevice: async (options: unknown) => { asked.push(options); return []; } });
    Object.defineProperty(navigator, 'hid', { configurable: true, value: hid });
    return { asked, restore: () => Reflect.deleteProperty(navigator, 'hid') };
}

test('no gamepad: a dim icon that says how to wake one', async () => {
    const view = await render(React.createElement(GamepadStatusIcon, { gamepad: null, boostHeld: false }));
    assert.equal(icon(view).getAttribute('aria-label'), 'No gamepad, press a button to wake it');
    const dim = colour(view);
    await view.rerender(React.createElement(GamepadStatusIcon, { gamepad: 'Xbox Controller', boostHeld: false }));
    assert.equal(icon(view).getAttribute('aria-label'), 'Xbox Controller connected');
    assert.notEqual(colour(view), dim);
    await view.rerender(React.createElement(GamepadStatusIcon, { gamepad: 'Xbox Controller', unused: true, boostHeld: false }));
    assert.equal(icon(view).getAttribute('aria-label'), 'Xbox Controller connected, not used: GAMEPAD is on Robot (host)');
    assert.equal(colour(view), dim);
    await view.unmount();
});

test('with WebHID the icon offers the DualSense feedback and a click asks the browser for it', async () => {
    const hid = fakeHid();
    const view = await render(React.createElement(GamepadStatusIcon, { gamepad: 'DualSense Wireless Controller', boostHeld: false }));
    assert.equal(
        icon(view).getAttribute('aria-label'),
        'DualSense Wireless Controller connected. Click to connect the DualSense light and R2 feedback.',
    );
    await act(async () => icon(view).click());
    assert.equal(hid.asked.length, 1);
    await view.unmount();
    hid.restore();
});

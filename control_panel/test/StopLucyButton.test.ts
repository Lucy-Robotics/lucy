import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { StopLucyButton } from '../src/Components/StopLucyButton.tsx';

const STOP_TOPIC = '/lucy/stop';

async function renderButton(isConnected = true) {
    const ros = fakeRosConnection();
    const view = await render(React.createElement(StopLucyButton, { isConnected }));
    return { ros, view };
}

const stopButton = () => document.querySelector<HTMLButtonElement>('button[aria-label="Stop Lucy"]')!;

const click = (button: HTMLElement) => act(async () => button.click());

const clickText = (text: string) => click(
    [...document.querySelectorAll('button')].find((button) => button.textContent?.trim() === text)!,
);

test('connecting offers the stop topic', async () => {
    const { ros, view } = await renderButton();
    assert.ok(ros.operations().includes(`advertise ${STOP_TOPIC}`));
    await view.unmount();
});

test('the button asks before stopping Lucy', async () => {
    const { ros, view } = await renderButton();
    await click(stopButton());
    assert.match(document.body.textContent!, /Stop Lucy\? The robot and the panel stop\./);
    assert.deepEqual(ros.published(STOP_TOPIC), []);
    await view.unmount();
});

test('confirming asks the launcher to stop Lucy', async () => {
    const { ros, view } = await renderButton();
    await click(stopButton());
    await clickText('Stop Lucy');
    assert.deepEqual(ros.published(STOP_TOPIC), ['stop']);
    await view.unmount();
});

test('cancelling stops nothing', async () => {
    const { ros, view } = await renderButton();
    await click(stopButton());
    await clickText('Cancel');
    assert.deepEqual(ros.published(STOP_TOPIC), []);
    assert.doesNotMatch(document.body.textContent!, /The robot and the panel stop/);
    await view.unmount();
});

test('without a connection the button is off and nothing is advertised', async () => {
    const { ros, view } = await renderButton(false);
    assert.ok(stopButton().disabled);
    assert.ok(!ros.operations().includes(`advertise ${STOP_TOPIC}`));
    await view.unmount();
});

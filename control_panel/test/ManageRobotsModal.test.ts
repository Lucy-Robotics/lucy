import './withoutMessageChannel.ts';
import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ManageRobotsModal } from '../src/Components/ControlPage/ManageRobotsModal.tsx';

const ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'] };

const box = (label: string) => [...document.querySelectorAll('label')].find((entry) => entry.textContent === label)!;
const command = () => document.querySelector('code')?.textContent ?? null;

test('every supported robot has a box, ticked when installed', async () => {
    const view = await render(React.createElement(ManageRobotsModal, { robots: ROBOTS, onClose: () => {} }));
    const ticked = ['InMoov i2', 'InMoov', 'SO-ARM101'].map((label) => box(label).querySelector('input')!.checked);
    assert.deepEqual(ticked, [false, true, true]);
    assert.equal(command(), null);
    await view.unmount();
});

test('ticking and unticking shows the lucy command to run', async () => {
    const view = await render(React.createElement(ManageRobotsModal, { robots: ROBOTS, onClose: () => {} }));
    await act(async () => box('InMoov i2').click());
    await act(async () => box('SO-ARM101').click());
    assert.equal(command(), 'lucy add inmoov_i2_urdf\nlucy remove so_arm101_urdf');
    assert.match(document.body.textContent!, /restart Lucy/);
    await view.unmount();
});

test('the running robot cannot be unticked', async () => {
    const view = await render(React.createElement(ManageRobotsModal, { robots: ROBOTS, onClose: () => {} }));
    await act(async () => box('InMoov').click());
    assert.ok(box('InMoov').querySelector('input')!.disabled);
    assert.equal(command(), null);
    await view.unmount();
});

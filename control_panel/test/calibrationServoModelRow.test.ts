/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import React from 'react';
import { chooseOption } from './chooseOption.ts';
import { render } from './react-harness.ts';
import { ServoModelRow } from '../src/features/hardwareConfiguration/calibration/ServoModelRow.tsx';

const AT_12V = 'sts3215/12v_345';
const AT_7V4 = 'sts3215/7v4_345';
const choice = { default: AT_12V, options: [AT_12V, AT_7V4] };
const jointWith = (actuator: string, model: string) => (
    { name: actuator, min_span: 100, full_turn: false, ticks: 10, actuator, model }
);

afterEach(() => document.body.replaceChildren());

async function renderRow(models: [string, string], choices: Record<string, typeof choice> = { pitch: choice, jaw: choice }) {
    const sent: unknown[] = [];
    const view = await render(React.createElement(ServoModelRow, {
        status: { joints: [jointWith('pitch', models[0]), jointWith('jaw', models[1])], model_choices: choices },
        busy: false,
        send: async (command: string, argument = '') => {
            sent.push([command, JSON.parse(argument)]);
            return true;
        },
    }));
    return { view, sent };
}

test('the model shared by every servo is shown', async () => {
    const { view } = await renderRow([AT_7V4, AT_7V4]);
    assert.equal(view.container.querySelector('.ant-select-content-has-value')?.textContent, AT_7V4);
    await view.unmount();
});

test('mixed servos show no model until one is chosen for all', async () => {
    const { view, sent } = await renderRow([AT_12V, AT_7V4]);
    assert.equal(view.container.querySelector('.ant-select-content-has-value'), null);
    await chooseOption(view.container, 'Servo model of every actuator', AT_7V4);
    assert.deepEqual(sent, [['fit_actuators', { pitch: AT_7V4, jaw: AT_7V4 }]]);
    await view.unmount();
});

test('an older server shows no row', async () => {
    const { view } = await renderRow([AT_12V, AT_12V], {});
    assert.equal(view.container.textContent, '');
    await view.unmount();
});

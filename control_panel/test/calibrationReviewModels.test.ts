/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import React from 'react';
import { chooseOption } from './chooseOption.ts';
import { render } from './react-harness.ts';
import { ReviewTable } from '../src/features/hardwareConfiguration/calibration/ReviewTable.tsx';

const AT_12V = 'sts3215/12v_345';
const AT_7V4 = 'sts3215/7v4_345';
const choice = { default: AT_12V, options: [AT_12V, AT_7V4] };
const joint = { min_span: 100, full_turn: false, ticks: 10 };
const status = {
    joints: [
        { ...joint, name: 'Pitch', actuator: 'pitch', model: AT_12V },
        { ...joint, name: 'Jaw', actuator: 'jaw', model: AT_7V4 },
    ],
    accepted: { Pitch: [120, 3800] as [number, number], Jaw: [1900, 3300] as [number, number] },
    model_choices: { pitch: choice, jaw: choice },
};

afterEach(() => document.body.replaceChildren());

async function renderReview(overrides: Partial<typeof status> = {}, busy = false) {
    const sent: unknown[] = [];
    const view = await render(React.createElement(ReviewTable, {
        status: { ...status, ...overrides },
        busy,
        redoDisabled: busy,
        send: async (command: string, argument = '') => {
            sent.push([command, command === 'fit_actuators' ? JSON.parse(argument) : argument]);
            return true;
        },
    }));
    return { view, sent };
}

test('the model of one joint is sent for its actuator', async () => {
    const { view, sent } = await renderReview();
    assert.match(view.container.textContent ?? '', /1900.*3300/);
    await chooseOption(view.container, 'Servo model of pitch', AT_7V4);
    assert.deepEqual(sent, [['fit_actuators', { pitch: AT_7V4 }]]);
    await view.unmount();
});

test('going back to the robot default sends its name', async () => {
    const { view, sent } = await renderReview();
    await chooseOption(view.container, 'Servo model of jaw', `${AT_12V} (robot default)`);
    assert.deepEqual(sent, [['fit_actuators', { jaw: AT_12V }]]);
    await view.unmount();
});

test('one choice sets the model of every joint', async () => {
    const { view, sent } = await renderReview();
    await chooseOption(view.container, 'Servo model of every actuator', AT_7V4);
    assert.deepEqual(sent, [['fit_actuators', { pitch: AT_7V4, jaw: AT_7V4 }]]);
    await view.unmount();
});

test('the models cannot change while a command runs', async () => {
    const { view } = await renderReview({}, true);
    assert.equal(view.container.querySelectorAll('.ant-select-disabled').length, 3);
    await view.unmount();
});

test('a leader arm or an older server shows no model', async () => {
    const { view } = await renderReview({ model_choices: {} as typeof status.model_choices });
    assert.equal(view.container.querySelectorAll('.ant-select').length, 0);
    assert.doesNotMatch(view.container.textContent ?? '', /Servo model/);
    await view.unmount();
});

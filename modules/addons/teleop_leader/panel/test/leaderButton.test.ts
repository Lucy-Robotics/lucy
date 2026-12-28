import { act, render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { ROUTES } from '@panel/Constants/routes.ts';
import { createPoseStore, followBlocker, NOT_RUNNING_HINT, railItem } from '../railItem.tsx';
import { LeaderHeader } from '../LeaderWindow.tsx';

const status = (over = {}) => ({
    enabled: true, device: '/dev/x', calibrated: true, reading: true, problem: false, message: 'reading', ...over,
});

test('LEADER needs the leader node running', () => {
    const item = railItem(null, false, () => {});
    assert.equal(item.disabled, true);
    assert.equal(item.disabledReason, NOT_RUNNING_HINT);
});

test('LEADER is red, not green, when the node reports a problem', () => {
    const broken = railItem(status({ reading: false, problem: true, message: 'cannot open' }), true, () => {});
    assert.equal(broken.danger, true);
    assert.equal(broken.active, false);
    assert.match(broken.label, /cannot open/);
});

test('the follower follows only with the leader read and Take control ON', () => {
    assert.match(followBlocker(status({ reading: false }), true)!, /leader/);
    assert.match(followBlocker(status(), false)!, /Take control/);
    assert.equal(followBlocker(status(), true), null);
});

test('the title lists what is wrong with the leader', async () => {
    const { leaderIssues } = await import('../railItem.tsx');
    assert.deepEqual(leaderIssues(status({ device: '' })).map((i) => i.text), ['Leader not found']);
    assert.deepEqual(leaderIssues(status({ calibrated: false })).map((i) => i.text), ['Not calibrated']);
    assert.deepEqual(leaderIssues(status()), []);
    assert.deepEqual(leaderIssues(null).map((i) => i.text), ['Leader node not running']);
});

test('an uncalibrated leader opens the calibration wizard on the leader', async () => {
    const Opened = () => {
        const { pathname, state } = useLocation();
        return React.createElement('output', null, `${pathname} ${state?.calibrate}`);
    };
    const view = await render(React.createElement(MemoryRouter, null,
        React.createElement(LeaderHeader, { status: status({ calibrated: false }), isSending: false }),
        React.createElement(Opened)));
    await act(async () => view.container.querySelector('button')!.click());
    assert.equal(view.container.querySelector('output')!.textContent, `${ROUTES.robotConfiguration} leader`);
    await view.unmount();
});

test('a leader read again starts without its old pose', () => {
    const store = createPoseStore();
    store.set({ Pitch: -1.9 });
    store.clear();
    assert.equal(store.get(), null);
});

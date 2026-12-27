import { act, render } from '@panel-test/react-harness.ts';
import { fakeClipboard } from '@panel-test/fakeClipboard.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { createPoseStore, followBlocker, NOT_RUNNING_HINT, railItem, LEADER_CALIBRATE_COMMAND } from '../railItem.tsx';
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

test('an uncalibrated leader offers its command with a Copy button, and its title copies nothing', async () => {
    const copied = fakeClipboard();
    const view = await render(React.createElement(LeaderHeader, { status: status({ calibrated: false }), isSending: false }));
    const [title] = view.container.querySelectorAll('span');
    assert.equal(title.textContent, 'Not calibrated');
    await act(async () => title.click());
    assert.deepEqual(copied, []);
    await act(async () => view.container.querySelector('button')!.click());
    assert.deepEqual(copied, [LEADER_CALIBRATE_COMMAND]);
    await view.unmount();
});

test('a leader read again starts without its old pose', () => {
    const store = createPoseStore();
    store.set({ Pitch: -1.9 });
    store.clear();
    assert.equal(store.get(), null);
});

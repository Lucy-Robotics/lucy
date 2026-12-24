import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createPoseStore, followBlocker, NOT_RUNNING_HINT, railItem } from '../railItem.tsx';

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
    assert.deepEqual(leaderIssues(status({ calibrated: false })).map((i) => i.text), ['Calibrate leader']);
    assert.deepEqual(leaderIssues(status()), []);
    assert.deepEqual(leaderIssues(null).map((i) => i.text), ['Leader node not running']);
});

test('a leader read again starts without its old pose', () => {
    const store = createPoseStore();
    store.set({ Pitch: -1.9 });
    store.clear();
    assert.equal(store.get(), null);
});

test('the window says why the leader is not followed', async () => {
    const { createElement } = await import('react');
    const { render } = await import('@panel-test/react-harness.ts');
    const { LeaderBody } = await import('../LeaderWindow.tsx');
    const refused = status({ reading: false, problem: true, message: 'Jaw is not calibrated' });
    const body = await render(createElement(LeaderBody, { status: refused, store: null }));
    assert.equal(body.container.textContent, 'Jaw is not calibrated');
    await body.rerender(createElement(LeaderBody, { status: status({ reading: false }), store: null }));
    assert.equal(body.container.textContent, '');
    await body.unmount();
});

test('Fast can be switched only with Control Robot off, and says why', async () => {
    const { createElement } = await import('react');
    const { render } = await import('@panel-test/react-harness.ts');
    const { LeaderHeader } = await import('../LeaderWindow.tsx');
    const { fastHint } = await import('../railItem.tsx');
    const asked: boolean[] = [];
    const header = (isSending: boolean, fast: boolean | null = false) => createElement(LeaderHeader, {
        status: status(), isSending, fast, switchingFast: false, onFast: (fast: boolean) => asked.push(fast),
    });
    const shown = await render(header(true));
    const toggle = () => shown.container.querySelector<HTMLInputElement>('input[type=checkbox]')!;
    assert.equal(toggle().disabled, true);
    assert.match(fastHint(true, false), /Release control/);
    await shown.rerender(header(false));
    toggle().click();
    assert.deepEqual(asked, [true]);
    await shown.rerender(header(false, null));
    assert.equal(toggle(), null);
    await shown.unmount();
});

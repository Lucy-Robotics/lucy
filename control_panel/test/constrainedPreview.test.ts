/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { useConstrainedPreview } from '../src/hooks/useConstrainedPreview.ts';
import { createJointMoveStore } from '../src/hooks/useJointMove.ts';
import type { JointConstraint } from '../src/features/jointConstraint.ts';

function fakeConstraint() {
    const asked: { value: number; resolve: (pose: Record<string, number>) => void }[] = [];
    const constraint: JointConstraint = {
        reason: 'held',
        move: () => () => {},
        preview: (_, value) => new Promise((resolve) => { asked.push({ value, resolve }); }),
        blockedMessage: () => '',
    };
    const answer = (index: number) => act(async () => asked[index].resolve({ a: asked[index].value }));
    return { constraint, asked, answer };
}

async function preview(constraint: JointConstraint) {
    const store = createJointMoveStore();
    const props = (held: JointConstraint | undefined) => ({ store, constraint: held, isSending: true });
    const hook = await renderHook(useConstrainedPreview, props(constraint));
    const drag = (value: number) => act(async () => store.move('a', value));
    const release = () => act(async () => store.release());
    return { hook, props, drag, release };
}

test('while the slider moves, one request runs at a time and the latest value is asked next', async () => {
    const { constraint, asked, answer } = fakeConstraint();
    const { hook, drag } = await preview(constraint);
    await drag(0.1);
    await drag(0.2);
    await drag(0.3);
    assert.deepEqual(asked.map(({ value }) => value), [0.1]);
    await answer(0);
    assert.deepEqual(asked.map(({ value }) => value), [0.1, 0.3]);
    await answer(1);
    assert.deepEqual(hook.result.current.preview, { a: 0.3 });
    await hook.unmount();
});

test('the preview of the released value stays once the slider is let go', async () => {
    const { constraint, answer } = fakeConstraint();
    const { hook, drag, release } = await preview(constraint);
    await drag(0.4);
    await act(async () => hook.result.current.ask('a', 0.4));
    await release();
    await answer(0);
    await answer(1);
    assert.deepEqual(hook.result.current.preview, { a: 0.4 });
    await hook.unmount();
});

test('a slider let go without a move takes its preview away', async () => {
    const { constraint, answer } = fakeConstraint();
    const { hook, drag, release } = await preview(constraint);
    await drag(0.4);
    await answer(0);
    await release();
    assert.equal(hook.result.current.preview, null);
    await hook.unmount();
});

test('an answer that comes after the constraint ended is ignored', async () => {
    const { constraint, answer } = fakeConstraint();
    const { hook, props, drag } = await preview(constraint);
    await drag(0.4);
    await hook.rerender(props(undefined));
    await answer(0);
    assert.equal(hook.result.current.preview, undefined);
    await hook.rerender(props({ ...constraint }));
    assert.equal(hook.result.current.preview, null);
    await hook.unmount();
});

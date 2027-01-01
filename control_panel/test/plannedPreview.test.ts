/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import ROSLIB from 'roslib';
import { usePlannedPreview } from '../src/hooks/usePlannedPreview.ts';
import { createJointMoveStore } from '../src/hooks/useJointMove.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';
import type { JointConstraint } from '../src/features/jointConstraint.ts';

const constraint: JointConstraint = { reason: 'held', heldLinkFor: () => 'tip', blockedMessage: () => '' };

function fakePlanner() {
    const ros = new ROSLIB.Ros({});
    const asked: { id: string; value: number }[] = [];
    ros.callOnConnection = (msg: { op: string; id?: string; args?: { positions: number[] } }) => {
        if (msg.op === 'call_service') asked.push({ id: msg.id!, value: msg.args!.positions[0] });
    };
    Object.defineProperty(RosService.getInstance(), 'rosConnection', { get: () => ros, configurable: true });
    const answer = (index: number) => act(async () => {
        const { id, value } = asked[index];
        ros.emit(id, { result: true, values: { success: true, joint_names: ['a'], positions: [value] } });
    });
    return { asked, answer };
}

async function preview() {
    const store = createJointMoveStore();
    const props = (held: JointConstraint | undefined) => ({ store, constraint: held, isSending: true });
    const hook = await renderHook(usePlannedPreview, props(constraint));
    const drag = (value: number) => act(async () => store.move('a', value));
    const release = () => act(async () => store.release());
    return { hook, props, drag, release };
}

test('while the slider moves, one request runs at a time and the latest value is asked next', async () => {
    const { asked, answer } = fakePlanner();
    const { hook, drag } = await preview();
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
    const { answer } = fakePlanner();
    const { hook, drag, release } = await preview();
    await drag(0.4);
    await act(async () => hook.result.current.ask('a', 0.4));
    await release();
    await answer(0);
    await answer(1);
    assert.deepEqual(hook.result.current.preview, { a: 0.4 });
    await hook.unmount();
});

test('a slider let go without a move takes its preview away', async () => {
    const { answer } = fakePlanner();
    const { hook, drag, release } = await preview();
    await drag(0.4);
    await answer(0);
    await release();
    assert.equal(hook.result.current.preview, null);
    await hook.unmount();
});

test('an answer that comes after the constraint ended is ignored', async () => {
    const { answer } = fakePlanner();
    const { hook, props, drag } = await preview();
    await drag(0.4);
    await hook.rerender(props(undefined));
    await answer(0);
    assert.equal(hook.result.current.preview, undefined);
    await hook.rerender(props({ ...constraint }));
    assert.equal(hook.result.current.preview, null);
    await hook.unmount();
});

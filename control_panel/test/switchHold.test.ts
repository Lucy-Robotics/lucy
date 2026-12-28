/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { useHeld, useSwitchHold } from '../src/hooks/useSwitchHold.ts';

const IDLE = { isSwitching: false, hasProblem: false, isSettled: true };

const renderHold = () => renderHook(({ value, ...input }: typeof IDLE & { value: string }) => {
    const isHeld = useSwitchHold(input);
    return { isHeld, shown: useHeld(value, isHeld) };
}, { ...IDLE, value: 'InMoov' });

test('the page keeps what it showed from the click until the new robot can be drawn', async () => {
    const hook = await renderHold();
    await hook.rerender({ ...IDLE, isSwitching: true, value: '' });
    assert.deepEqual(hook.result.current, { isHeld: true, shown: 'InMoov' });
    await hook.rerender({ ...IDLE, isSettled: false, value: '' });
    assert.deepEqual(hook.result.current, { isHeld: true, shown: 'InMoov' });
    await hook.rerender({ ...IDLE, value: 'Marty' });
    assert.deepEqual(hook.result.current, { isHeld: false, shown: 'Marty' });
    await hook.unmount();
});

test('a failed switch shows the live page', async () => {
    const hook = await renderHold();
    await hook.rerender({ ...IDLE, isSwitching: true, value: '' });
    await hook.rerender({ ...IDLE, isSwitching: true, hasProblem: true, value: 'failed' });
    assert.deepEqual(hook.result.current, { isHeld: false, shown: 'failed' });
    await hook.unmount();
});

test('a robot that never comes after its switch does not hold the page for ever', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const hook = await renderHold();
    await hook.rerender({ ...IDLE, isSwitching: true, value: '' });
    await hook.rerender({ ...IDLE, isSettled: false, value: '' });
    await act(async () => t.mock.timers.tick(10_000));
    assert.equal(hook.result.current.isHeld, false);
    await hook.unmount();
});

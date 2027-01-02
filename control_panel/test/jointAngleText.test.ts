/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setShowDegrees, useShowDegrees } from '../src/hooks/useShowDegrees.ts';
import { shownAngleText, toShownAngle } from '../src/Utils/jointAngleText.ts';

test('an angle reads the same everywhere, in the unit of the settings', async () => {
    const hook = await renderHook(() => useShowDegrees(), {});
    const text = (rad: number) => shownAngleText(toShownAngle(rad, hook.result.current), hook.result.current);
    assert.equal(text(Math.PI / 4), '45.0°');
    assert.equal(text(-0.0001), '0.0°', 'no minus sign on zero');
    await act(async () => setShowDegrees(false));
    assert.equal(text(Math.PI / 4), '0.785 rad');
    assert.equal(localStorage.getItem('showDegreesEnabled'), 'false');
    await hook.unmount();
});

test('the unit still changes when the browser blocks the storage', async (t) => {
    const hook = await renderHook(() => useShowDegrees(), {});
    t.after(hook.unmount);
    await act(async () => setShowDegrees(true));
    const storage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')!;
    t.after(() => Object.defineProperty(globalThis, 'localStorage', storage));
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: () => { throw new Error('blocked'); } });
    await act(async () => setShowDegrees(false));
    assert.equal(hook.result.current, false);
});

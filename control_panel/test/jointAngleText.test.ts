/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { setShowDegrees, useShowDegrees } from '../src/hooks/useShowDegrees.ts';
import { shownAngleText, toShownAngle } from '../src/Utils/jointAngleText.ts';

globalThis.Event = window.Event;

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

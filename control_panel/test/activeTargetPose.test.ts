/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { JointControlState } from '../src/Constants/robotTypes.ts';
import { useActiveTargetPose } from '../src/hooks/useActiveTargetPose.ts';
import { createJointMoveStore } from '../src/hooks/useJointMove.ts';
import type { JointPositions } from '../src/Utils/jointStateMessage.ts';

const MINUTE_MS = 60_000;
const jawAt = (actualValue: number): JointControlState => ({
    name: 'Jaw', currentValue: 0, targetValue: 0, actualValue, minValue: 0, maxValue: 1, type: 'revolute', category: 'arm',
});

test('a jaw stopped by an object keeps its target until it gets there or control ends', async (t) => {
    t.mock.timers.enable({ apis: ['setInterval', 'setTimeout'] });
    const store = createJointMoveStore();
    let pose: JointPositions | null = null;
    const Probe = ({ actual, isSending }: { actual: number; isSending: boolean }) => {
        pose = useActiveTargetPose(store, [jawAt(actual)], isSending);
        return null;
    };
    const view = await render(React.createElement(Probe, { actual: 0.2, isSending: true }));
    await act(async () => t.mock.timers.tick(MINUTE_MS));
    assert.deepEqual(pose, { Jaw: 0 });
    await view.rerender(React.createElement(Probe, { actual: 0.01, isSending: true }));
    assert.equal(pose, null);
    await view.rerender(React.createElement(Probe, { actual: 0.2, isSending: false }));
    assert.equal(pose, null);
    await view.unmount();
});

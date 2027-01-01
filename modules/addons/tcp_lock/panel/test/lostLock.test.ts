import { act, renderHook } from '@panel-test/react-harness.ts';
import { describeRobot } from '@panel-test/describeRobot.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { message } from 'antd';
import type { ControlPage } from '@panel/features/panelModules.ts';
import tcpLock from '../index.tsx';
import { ARM_LIMITS, ARM_URDF } from './arm.ts';

const page = (pose: Record<string, number>): ControlPage => ({
    isSending: true,
    joints: Object.entries(ARM_LIMITS).map(([name, { min, max }]) => ({
        name, currentValue: pose[name] ?? 0, targetValue: 0, minValue: min, maxValue: max, type: 'revolute', category: 'Arm',
    })),
    loadPose: () => {},
    publishPose: () => {},
    moveJointFraction: () => {},
});

test('the lock ends when something else moves the arm, as a servo that lets go', async () => {
    const warnings: unknown[] = [];
    message.warning = ((content: unknown) => { warnings.push(content); }) as typeof message.warning;
    await describeRobot(ARM_URDF);
    const hook = await renderHook(tcpLock.useWindow, page({}));
    await act(async () => hook.result.current.railItem.onClick!());
    await hook.rerender(page({ Wrist_Roll: 0.001 }));
    assert.ok(hook.result.current.jointConstraint);
    await hook.rerender(page({ Pitch: 0.2 }));
    assert.equal(hook.result.current.jointConstraint, undefined);
    assert.deepEqual(warnings, ['TCP unlocked: the arm moved']);
    await hook.unmount();
    await describeRobot(null);
});

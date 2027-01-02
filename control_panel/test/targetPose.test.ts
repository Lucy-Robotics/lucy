import { test } from 'node:test';
import assert from 'node:assert/strict';
import { actualPoseOf, isPoseReached, targetPoseOf } from '../src/Utils/targetPose.ts';
import type { JointControlState } from '../src/Constants/robotTypes.ts';

const SHOULDER = 'left_shoulder_z_link_joint';
const slider = (currentValue: number): JointControlState => ({
    name: SHOULDER, currentValue, targetValue: currentValue, minValue: 0, maxValue: Math.PI, type: 'revolute', category: 'Left',
});

test('a slider being moved sets the target instead of its committed value', () => {
    assert.deepEqual(targetPoseOf([slider(1.5)], null), { [SHOULDER]: 1.5 });
    assert.deepEqual(targetPoseOf([slider(1.5)], { name: SHOULDER, value: 2 }), { [SHOULDER]: 2 });
});

test('the actual pose lists only the joints the robot reported', () => {
    assert.deepEqual(actualPoseOf([{ ...slider(0), actualValue: 1.5 }]), { [SHOULDER]: 1.5 });
    assert.deepEqual(actualPoseOf([slider(0)]), {});
});

test('the pose counts as reached only within the tolerance', () => {
    assert.ok(isPoseReached({ [SHOULDER]: 0.5 }, { [SHOULDER]: 0.51 }));
    assert.ok(!isPoseReached({ [SHOULDER]: 0.5 }, { [SHOULDER]: 0.7 }));
});

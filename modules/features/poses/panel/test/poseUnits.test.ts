import '../../../../../control_panel/test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isJointAnglePose } from '../poseUnits.ts';
import { storageService } from '../storage.service.ts';

const pose = { id: 'p', name: 'rest', timestamp: 0, joints: { left_wrist_z_link_joint: 2.618 } };

test('a pose saved in joint angles can be loaded', () => {
    assert.ok(isJointAnglePose({ ...pose, unit: 'joint' }));
});

test('a pose saved before joint angles, in servo angles, is refused', () => {
    assert.ok(!isJointAnglePose(pose));
});

test('a new pose is saved in joint angles, so it can be loaded after a recalibration', async () => {
    const pose = await storageService.savePose('wave', [{ name: 'jaw', currentValue: 0.7, targetValue: 0.7, minValue: 0.4, maxValue: 2.6, type: 'revolute' }]);
    assert.equal(pose.unit, 'joint');
    const stored = await storageService.loadPose(pose.id);
    assert.equal(stored?.unit, 'joint');
    assert.deepEqual(stored?.joints, { jaw: 0.7 });
});

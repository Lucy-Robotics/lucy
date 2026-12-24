import { renderScene } from '@panel-test/r3f-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { URDFJoint, URDFRobot } from 'urdf-loader/src/URDFClasses.js';
import { LeaderArm } from '../LeaderArm.tsx';
import { createPoseStore } from '../railItem.tsx';

function leaderLook() {
    const model = new URDFRobot();
    const pitch = new URDFJoint();
    Object.assign(pitch, { name: 'Pitch', urdfName: 'Pitch', jointType: 'revolute', axis: new THREE.Vector3(0, 0, 1) });
    model.add(pitch);
    Object.assign(model, { joints: { Pitch: pitch }, links: {} });
    return { look: { model, triggerJoint: null }, pitch };
}

test('a leader that does not move is drawn in its measured pose, not at zero', async () => {
    const { look, pitch } = leaderLook();
    const store = createPoseStore();
    store.set({ Pitch: -1.9 });
    const arm = (leader: typeof look | null) =>
        React.createElement(React.StrictMode, null, React.createElement(LeaderArm, { leader, store }));
    const view = await renderScene(arm(null));
    await view.update(arm(look));
    await view.advanceFrames(1, 0.016);
    assert.equal(pitch.angle, -1.9);

    store.set({ Pitch: -1.9 });
    await view.advanceFrames(1, 0.016);
    assert.equal(pitch.angle, -1.9);
    await view.unmount();
});

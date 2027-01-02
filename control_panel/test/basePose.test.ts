/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { renderScene } from './r3f-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { URDFJoint, URDFLink, URDFRobot } from 'urdf-loader/src/URDFClasses.js';
import { RobotFKModel } from '../src/Components/RobotFKModel.tsx';
import { RobotGhost } from '../src/Components/RobotGhost.tsx';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { createInvalidateSpy, scene } from './invalidateSpy.ts';

const SWUNG = {
    pose: { pose: { position: { x: 0.1, y: -0.2, z: 0.1 }, orientation: { x: 0, y: 0.6, z: 0, w: 0.8 } } },
};

function humanoid() {
    const robot = new URDFRobot();
    const joint = Object.assign(new URDFJoint(), { name: 'knee', urdfName: 'knee', jointType: 'revolute' });
    const leg = Object.assign(new URDFLink(), { name: 'leg', urdfName: 'leg' });
    robot.add(joint);
    joint.add(leg);
    Object.assign(robot, { joints: { knee: joint }, links: { leg } });
    return robot;
}

test('a swinging base moves the robot and its ghost, and a still one asks for no frame', async (t) => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const [robot, ghost] = [humanoid(), humanoid()];
    const { spy, probe } = createInvalidateSpy();
    const view = await renderScene(scene(probe, React.createElement(
        RobotFKModel,
        { robot, jointAngles: new Map(), focusColor: '#00ff00' },
        React.createElement(RobotGhost, { ghost, robot, pose: { knee: 0.5 }, opacity: 0.4 }),
    )));
    t.after(() => view.unmount());
    await view.advanceFrames(60, 0.016);

    const before = spy.calls;
    await ros.receiveMessage('/odom', SWUNG);
    assert.ok(spy.calls > before, 'a frame is asked for');
    await view.advanceFrames(1, 0.016);
    for (const model of [robot, ghost]) {
        assert.deepEqual(model.position.toArray(), [0.1, -0.2, 0.1]);
        assert.deepEqual(model.quaternion.toArray(), [0, 0.6, 0, 0.8]);
    }

    const still = spy.calls;
    await ros.receiveMessage('/odom', SWUNG);
    assert.equal(spy.calls, still);
});

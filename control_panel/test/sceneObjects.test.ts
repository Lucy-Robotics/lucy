/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { createInvalidateSpy, scene as sceneOf } from './invalidateSpy.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { SceneObjects } from '../src/Components/SceneObjects.tsx';

const TOPIC = '/lucy/scene_objects';
const box = (x: number) => ({
    markers: [{
        id: 7,
        type: 1,
        pose: { position: { x, y: 0.1, z: 0.5 }, orientation: { x: 0, y: 0, z: 0, w: 1 } },
        scale: { x: 0.2, y: 0.4, z: 0.1 },
        color: { r: 0.8, g: 0.1, b: 0.1, a: 1 },
    }],
});

test('the boxes of a simulation show at their place, follow it, and go when it stops', async (t) => {
    const { setConnection, receiveMessage } = fakeRosConnection();
    await setConnection('connected');
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { spy, probe } = createInvalidateSpy();
    const view = await renderScene(sceneOf(probe, React.createElement(SceneObjects)));
    const meshes = () => view.scene.findAllByType('Mesh').map(({ instance }) => instance as unknown as THREE.Mesh);
    assert.equal(meshes().length, 0);

    await receiveMessage(TOPIC, box(1));
    const [mesh] = meshes();
    const place = () => mesh.getWorldPosition(new THREE.Vector3()).toArray().map((value) => +value.toFixed(6));
    assert.deepEqual(place(), [1, 0.5, -0.1], 'the z axis of ROS goes up in the view');
    assert.deepEqual(mesh.scale.toArray(), [0.2, 0.4, 0.1]);
    assert.equal((mesh.material as THREE.MeshStandardMaterial).color.getHexString(), 'cc1a1a');

    const drawn = spy.calls;
    await receiveMessage(TOPIC, box(1));
    assert.equal(spy.calls, drawn, 'a box that stays still asks for no frame');
    await receiveMessage(TOPIC, box(2));
    assert.ok(spy.calls > drawn);
    assert.equal(place()[0], 2);
    assert.equal(meshes()[0], mesh);

    await act(async () => t.mock.timers.tick(1500));
    assert.equal(meshes().length, 0);
    await view.unmount();
});

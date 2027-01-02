/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { renderScene } from './r3f-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { useThree } from '@react-three/fiber';
import { followBase } from '../src/Utils/camera.utils.ts';
import { CameraViewTween } from '../src/Components/CameraViewTween.tsx';

test('following a driving base keeps the camera offset to it', () => {
    const camera = new THREE.Vector3(0, 2, 3);
    const target = new THREE.Vector3(0, 1, 0);
    const offset = camera.clone().sub(target);
    const from = new THREE.Vector3(0, 0, 0);
    const to = new THREE.Vector3(4, 0, -2.5);
    assert.equal(followBase(camera, target, from, to), true);
    assert.deepEqual(target.toArray(), [4, 1, -2.5]);
    assert.ok(camera.clone().sub(target).distanceTo(offset) < 1e-12);
});

test('a base that does not move leaves the camera alone', () => {
    const camera = new THREE.Vector3(0, 2, 3);
    const target = new THREE.Vector3(0, 1, 0);
    const still = new THREE.Vector3(1, 0, 1);
    assert.equal(followBase(camera, target, still, still.clone()), false);
    assert.deepEqual(camera.toArray(), [0, 2, 3]);
    assert.deepEqual(target.toArray(), [0, 1, 0]);
});

test('a view change ends on the base where it drove to during the change', async () => {
    const orbit = Object.assign(new THREE.EventDispatcher(), { target: new THREE.Vector3(), update: () => {} });
    const base = new THREE.Object3D();
    let camera!: THREE.Camera;
    const Camera: React.FC = () => {
        camera = useThree((s) => s.camera);
        React.useMemo(() => camera.position.set(0, 0, 5), []);
        return null;
    };
    const request = { id: 1, direction: new THREE.Vector3(1, 0, 0) };
    const view = await renderScene(React.createElement(React.Fragment, null,
        React.createElement(Camera),
        React.createElement(CameraViewTween, { request, controlsRef: { current: orbit } as never, anchor: base })));
    await view.advanceFrames(5, 0.016);
    base.position.set(3, 0, -2);
    await view.advanceFrames(60, 0.016);
    assert.ok(orbit.target.distanceTo(new THREE.Vector3(3, 0, -2)) < 1e-6, 'the view ends on the moved base');
    assert.ok(camera.position.distanceTo(new THREE.Vector3(8, 0, -2)) < 1e-6, 'from the requested side');
    await view.unmount();
});

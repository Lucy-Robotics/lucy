/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, wait } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { createInvalidateSpy, scene as sceneOf } from './invalidateSpy.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { deflateSync } from 'node:zlib';
import React from 'react';
import * as THREE from 'three';
import { SceneObjects } from '../src/Components/SceneObjects.tsx';
import { RobotStream } from '../src/Services/api/robotStream.ts';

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

function stlOf(points: number[][]) {
    const bytes = Buffer.alloc(84 + 50);
    bytes.writeUInt32LE(1, 80);
    points.flat().forEach((value, i) => bytes.writeFloatLE(value, 96 + 4 * i));
    return bytes;
}

test('an object with a mesh is drawn from its file, at the size of its box', async () => {
    Object.defineProperty(RobotStream.getInstance(), 'isOpen', { get: () => true, configurable: true });
    Object.defineProperty(RobotStream.getInstance(), 'basePath', { get: () => '/api', configurable: true });
    const glb = await fs.readFile(new URL('../../modules/robots/so_arm101_urdf/description/objects/light/hollow_cube.stl.glb', import.meta.url));
    const asked: string[] = [];
    let served = false;
    globalThis.fetch = (async (url: string) => {
        asked.push(decodeURIComponent(url));
        if (!served || url.endsWith('/robot/meshes')) return new Response('', { status: 404 });
        if (decodeURIComponent(url).includes('compressed')) return new Response(glb, { headers: { 'x-lucy-mesh-encoding': 'glb' } });
        return new Response(deflateSync(stlOf([[0, 0, 0], [40, 0, 40], [0, 20, 10]])), { headers: { 'x-lucy-mesh-encoding': 'zlib' } });
    }) as typeof fetch;
    const { setConnection, receiveMessage } = fakeRosConnection();
    await setConnection('connected');
    const view = await renderScene(React.createElement(SceneObjects));
    const mesh = () => view.scene.findAllByType('Mesh')[0].instance as unknown as THREE.Mesh;
    const drawn = (file: string) => ({ markers: [{ ...box(1).markers[0], type: 10, mesh_resource: `file:///robot/${file}` }] });

    await receiveMessage(TOPIC, drawn('lost.stl'));
    await act(async () => wait(50));
    assert.equal(mesh().geometry.type, 'BoxGeometry', 'a file that does not come leaves the box');

    served = true;
    for (const file of ['cube.stl', 'compressed.stl']) {
        await receiveMessage(TOPIC, drawn(file));
        await act(async () => wait(50));
        assert.ok(asked.some((url) => url.includes(`file:///robot/${file}`)));
        assert.notEqual(mesh().geometry.type, 'BoxGeometry', file);
        mesh().geometry.computeBoundingBox();
        const { min, max } = mesh().geometry.boundingBox!;
        const rounded = (corner: THREE.Vector3) => corner.toArray().map((value) => +value.toFixed(6));
        assert.deepEqual([rounded(min), rounded(max)], [[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]]);
        assert.deepEqual(mesh().scale.toArray(), [0.2, 0.4, 0.1]);
    }
    await view.unmount();
});

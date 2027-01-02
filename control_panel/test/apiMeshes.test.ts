/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { fetchApiMesh } from '../src/Services/api/meshes.ts';
import { RobotStream } from '../src/Services/api/robotStream.ts';
import { payloadBytes } from '../src/Utils/mesh.utils.ts';

const GLB = new Uint8Array([0x67, 0x6c, 0x54, 0x46, 2, 0, 0, 0]);
let streamOpen = true;
let requested: string[] = [];

function answer(status: number, body: BodyInit, encoding?: string) {
    globalThis.fetch = (async (url: string) => {
        requested.push(url);
        return new Response(body, { status, headers: encoding ? { 'x-lucy-mesh-encoding': encoding } : {} });
    }) as typeof fetch;
}

beforeEach(() => {
    streamOpen = true;
    requested = [];
    Object.defineProperty(RobotStream.getInstance(), 'isOpen', { get: () => streamOpen, configurable: true });
    Object.defineProperty(RobotStream.getInstance(), 'basePath', { get: () => '/api', configurable: true });
});

test('a GLB from the API arrives as raw bytes', async () => {
    answer(200, GLB, 'glb');
    const payload = await fetchApiMesh('package://arm/base.glb', 'light');
    assert.equal(payload?.encoding, 'glb');
    assert.deepEqual(payloadBytes(payload!), GLB);
    assert.equal(requested[0], '/api/robot/mesh?path=package%3A%2F%2Farm%2Fbase.glb&quality=light');
});

test('a text mesh from the API arrives as text', async () => {
    answer(200, '<COLLADA/>', 'utf8');
    assert.deepEqual(await fetchApiMesh('arm.dae'), { data: '<COLLADA/>', encoding: 'utf8' });
});

test('a mesh the API does not find fails with its reason', async () => {
    answer(404, 'mesh not found: base.glb');
    await assert.rejects(fetchApiMesh('base.glb'), /mesh not found: base\.glb \(base\.glb\)/);
});

test('an API without the ROS link leaves the mesh to the ROS bridge', async () => {
    answer(503, 'meshes need the ROS link');
    assert.equal(await fetchApiMesh('base.glb'), null);
});

test('a closed API stream skips the request', async () => {
    streamOpen = false;
    answer(200, GLB, 'glb');
    assert.equal(await fetchApiMesh('base.glb'), null);
    assert.deepEqual(requested, []);
});

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { RobotStream } from '../src/Services/api/robotStream.ts';
import { openMeshSource } from '../src/Services/meshes/meshSource.ts';

let single = 0;

beforeEach(() => {
    single = 0;
    Object.defineProperty(RobotStream.getInstance(), 'isOpen', { get: () => true, configurable: true });
    Object.defineProperty(RobotStream.getInstance(), 'basePath', { get: () => '/api', configurable: true });
    globalThis.fetch = (async (url: string, init?: RequestInit) => {
        if (!url.endsWith('/robot/meshes')) {
            single++;
            return new Response('<COLLADA/>', { headers: { 'x-lucy-mesh-encoding': 'utf8' } });
        }
        init?.signal?.throwIfAborted();
        return new Response('', { status: 404 });
    }) as typeof fetch;
});

test('a mesh the stream did not bring is asked alone', async () => {
    const meshOf = openMeshSource(['a.dae'], 'full', new AbortController().signal);
    assert.equal((await meshOf('a.dae')).data, '<COLLADA/>');
    assert.equal(single, 1);
});

test('a cancelled load asks for no mesh', async () => {
    const load = new AbortController();
    const meshOf = openMeshSource(['a.dae'], 'full', load.signal);
    load.abort();
    await assert.rejects(meshOf('a.dae'), { name: 'AbortError' });
    assert.equal(single, 0);
});

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { streamApiMeshes } from '../src/Services/api/meshStreams.ts';
import { RobotStream } from '../src/Services/api/robotStream.ts';

const signal = () => new AbortController().signal;
let streamOpen = true;
let asked: string[][] = [];

const frame = (tag: number, text: string) => {
    const bytes = new TextEncoder().encode(text);
    return new Uint8Array([tag, bytes.length, 0, 0, 0, ...bytes]);
};

function answer(frames: (paths: string[]) => Uint8Array[], { size = 3, breaks = false } = {}) {
    globalThis.fetch = (async (_url: string, init: RequestInit) => {
        const { paths } = JSON.parse(String(init.body));
        asked.push(paths);
        const all = frames(paths).flatMap((f) => [...f]);
        return new Response(new ReadableStream({
            pull(controller) {
                if (all.length) controller.enqueue(new Uint8Array(all.splice(0, size)));
                else if (breaks) controller.error(new Error('connection lost'));
                else controller.close();
            },
        }));
    }) as typeof fetch;
}

beforeEach(() => {
    streamOpen = true;
    asked = [];
    Object.defineProperty(RobotStream.getInstance(), 'isOpen', { get: () => streamOpen, configurable: true });
    Object.defineProperty(RobotStream.getInstance(), 'basePath', { get: () => '/api', configurable: true });
});

test('each mesh reaches its path, whatever the cut of the chunks', async () => {
    for (const size of [1, 7, 1000]) {
        asked = [];
        answer((paths) => paths.map((p) => frame(p === 'c.dae' ? 3 : 1, `mesh ${p}`)), { size });
        const meshes = streamApiMeshes(['a', 'b', 'c.dae', 'd', 'e', 'a'], 'full', signal());
        assert.deepEqual(asked, [['a', 'e'], ['b'], ['c.dae'], ['d']]);
        assert.deepEqual((await meshes.get('e'))?.bytes, new TextEncoder().encode('mesh e'));
        assert.deepEqual(await meshes.get('c.dae'), { data: 'mesh c.dae', encoding: 'utf8' });
    }
});

test('a missing mesh and the meshes after a lost connection are left to the request per mesh', async () => {
    answer((paths) => (paths.includes('a') ? [frame(1, 'A')] : [frame(0, '')]), { breaks: true });
    const meshes = streamApiMeshes(['a', 'gone', 'c', 'd', 'after a'], 'full', signal());
    assert.equal((await meshes.get('a'))?.encoding, 'glb');
    assert.equal(await meshes.get('gone'), null);
    assert.equal(await meshes.get('after a'), null);
});

test('an API without the route leaves every mesh to the request per mesh', async () => {
    globalThis.fetch = (async () => new Response('', { status: 404 })) as typeof fetch;
    const meshes = streamApiMeshes(['a', 'b'], 'full', signal());
    assert.deepEqual(await Promise.all(meshes.values()), [null, null]);
});

test('a closed API link streams nothing', () => {
    streamOpen = false;
    assert.equal(streamApiMeshes(['a'], 'full', signal()).size, 0);
});

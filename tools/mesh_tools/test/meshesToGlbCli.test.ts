/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import { after, before, test } from 'node:test';
import { promisify } from 'node:util';
import { tempDir, writeFixtures } from './meshFixtures.ts';

const run = promisify(execFile);
const QUALITIES = ['full', 'light'];

let meshes: string;
let files: Record<'dae' | 'stl' | 'obj', string>;

const cli = async () => {
    const args = ['src/cli.ts', meshes];
    return (await run(process.execPath, args)).stdout;
};
const glbs = async (dir: string) => (await fs.readdir(dir)).filter((n) => n.endsWith('.glb')).sort();
const contents = async () => Promise.all(QUALITIES.flatMap(async (q) => Promise.all((await glbs(path.join(meshes, q))).map((n) => fs.readFile(path.join(meshes, q, n))))));

before(async () => {
    meshes = await tempDir();
    await fs.mkdir(path.join(meshes, 'archive'));
    files = await writeFixtures(meshes);
    await fs.writeFile(path.join(meshes, 'broken.obj'), 'not a mesh');
    await fs.copyFile(files.stl, path.join(meshes, 'archive', 'old.stl'));
});
after(() => fs.rm(meshes, { recursive: true, force: true }));

test('the converter writes a GLB in a folder per quality beside each mesh, reports a broken one, and skips archive', async () => {
    assert.match(await cli(), /3 converted, 1 failed/);
    const expected = Object.values(files).map((file) => `${path.basename(file)}.glb`).sort();
    for (const quality of QUALITIES) assert.deepEqual(await glbs(path.join(meshes, quality)), expected);
    assert.deepEqual(await glbs(meshes), []);
    assert.deepEqual((await fs.readdir(path.join(meshes, 'archive'))).sort(), ['old.stl']);
});

test('converting again gives byte-identical GLBs so git sees no change', async () => {
    const first = await contents();
    await cli();
    assert.deepEqual(await contents(), first);
});

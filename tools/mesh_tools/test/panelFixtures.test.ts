/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { after, before, test } from 'node:test';
import { boxTriangles, tempDir, writeFixtures } from './meshFixtures.ts';

const { provideDomForLoaders } = await import('../src/nodeDom.ts');
const { meshToGlbs } = await import('../src/meshToGlb.ts');

const panelFixtures = new URL('../../../control_panel/test/fixtures/meshes/', import.meta.url);

let dir: string;
let files: Record<'dae' | 'stl' | 'obj', string>;
before(async () => { await provideDomForLoaders(); dir = await tempDir(); files = await writeFixtures(dir, boxTriangles()); });
after(() => fs.rm(dir, { recursive: true, force: true }));

for (const kind of ['dae', 'stl', 'obj'] as const) {
    test(`the control panel's ${kind} fixture GLB is the one mesh_tools writes today`, async () => {
        const written = Buffer.from((await meshToGlbs(files[kind])).get('full')!);
        const committed = await fs.readFile(new URL(`part.${kind}.full.glb`, panelFixtures));
        assert.ok(written.equals(committed), `regenerate control_panel/test/fixtures/meshes/part.${kind}.full.glb`);
    });
}

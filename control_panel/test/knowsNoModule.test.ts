/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const SOURCE = new URL('../src/', import.meta.url);
const CATALOG = new URL('../../installer/modules.json', import.meta.url);

/** Module ids that are also plain words of the panel: only a reader can tell them apart. */
const PLAIN_WORDS = ['cli', 'hardware', 'navigation', 'poses', 'random', 'reset', 'sensors'];

/** What is left to move into the modules. Never add a file here. */
const STILL_NAMES_ONE = {
    'Services/lucyd/launch.ts': ['gazebo'],
    'Utils/generatedFiles.ts': ['inmoov'],
    'Utils/jointSpace.ts': ['emulator', 'gazebo'],
    'Utils/robotPackages.ts': ['so_arm101'],
};

const withoutComments = (code: string) => code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|\s)\/\/.*$/gm, '');

function moduleNames(): string[] {
    const { modules } = JSON.parse(readFileSync(CATALOG, 'utf8')) as { modules: { id: string; module_type: string }[] };
    const ids = modules.filter(({ module_type }) => ['robot', 'addon', 'backend'].includes(module_type)).map(({ id }) => id.replace(/_urdf$/, ''));
    return ids.filter((id) => !PLAIN_WORDS.includes(id));
}

const namesIn = (code: string, names: string[]) =>
    names.filter((name) => new RegExp(name.replace(/_/g, '[-_ ]?'), 'i').test(withoutComments(code))).sort();

test('the panel names no robot, addon or backend', () => {
    const names = moduleNames();
    assert.ok(names.includes('gazebo') && names.includes('so_arm101') && names.includes('teleop_leader'));
    const found = readdirSync(SOURCE, { recursive: true, encoding: 'utf8' })
        .filter((file) => /\.(tsx?|css)$/.test(file))
        .map((file) => [file.replaceAll('\\', '/'), namesIn(readFileSync(new URL(file, SOURCE), 'utf8'), names)] as const)
        .filter(([, named]) => named.length > 0);
    assert.deepEqual(Object.fromEntries(found), STILL_NAMES_ONE, 'read it from the module, see "Always" in control_panel/CLAUDE.md');
});

test('a name is found in any writing, but not in a comment', () => {
    assert.deepEqual(namesIn("backend === 'mujoco' ? 'MuJoCo' : ''", ['mujoco']), ['mujoco']);
    assert.deepEqual(namesIn("label: 'SO-ARM101'", ['so_arm101']), ['so_arm101']);
    assert.deepEqual(namesIn('/** e.g. `so_arm101_urdf` */\nconst a = 1; // Gazebo', ['so_arm101', 'gazebo']), []);
});

/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import React from 'react';
import { BackendMenuButton } from '../src/Components/ControlPage/BackendMenuButton.tsx';
import { groupBackends, type BackendTags } from '../src/Utils/backendGroups.ts';
import { backendSwitchMenu } from '../src/Utils/backendSwitchMenu.ts';

const TAGS: BackendTags = {
    hardware: ['robot'],
    toy: ['robot', 'simulation', 'no-physics'],
    mujoco: ['robot', 'simulation'],
};

interface Entry { key?: string; label?: string; extra?: string; children?: Entry[] }

const grouped = (tags: BackendTags) => groupBackends(backendSwitchMenu('hardware', Object.keys(tags), () => {}, () => {}), tags).items as Entry[];
const keysOf = (entry?: Entry) => entry?.children?.map(({ key }) => key);

test('the backends are grouped by the tags of their unit, and Manage backends stays below', () => {
    const entries = grouped(TAGS);
    assert.deepEqual(entries.map(({ key }) => key), ['Simulation', 'Real robot', 'backend-divider', 'manage-backends']);
    assert.deepEqual([keysOf(entries[0]), keysOf(entries[1])], [['toy', 'mujoco'], ['hardware']]);
    assert.deepEqual(entries[0].children!.map(({ extra }) => extra), ['(no physics)', undefined]);
});

test('a backend that does not say that it simulates is listed as a real robot', () => {
    const entries = grouped({ other_arm: ['robot'], untagged: [] });
    assert.deepEqual(entries.map(({ key }) => key), ['Real robot', 'backend-divider', 'manage-backends']);
    assert.deepEqual(keysOf(entries[0]), ['other_arm', 'untagged']);
});

test('of the backends of Lucy, only hardware is a real robot', () => {
    const manifest = readFileSync(new URL('../../modules/lucy/module.toml', import.meta.url), 'utf8');
    const units = manifest.matchAll(/^\[units\."(\w+)@"\]\r?\ntype = "target"\r?\ntags = (\[.*\])/gm);
    const entries = grouped(Object.fromEntries([...units].map(([, id, tags]) => [id, JSON.parse(tags)])));
    assert.deepEqual(keysOf(entries[1]), ['hardware']);
    assert.equal(entries[0].children!.filter(({ extra }) => extra === '(no physics)').length, 1);
});

test('the groups are named for screen readers, and the button keeps the short name', async () => {
    const picked: string[] = [];
    const view = await render(React.createElement(BackendMenuButton, {
        backend: 'toy', backends: Object.keys(TAGS), tags: TAGS, switchingTo: null, blockedReason: null,
        onSelect: (backend: string) => picked.push(backend), refused: { robotName: 'Marty', backends: ['mujoco'] },
    }));
    const button = view.container.querySelector('button')!;
    assert.equal(button.getAttribute('aria-label'), 'Backend: Toy');
    await act(async () => button.click());
    const named = (label: string) => document.querySelector(`[role="menu"] [role="group"][aria-label="${label}"]`);
    assert.ok(await waitFor(() => !!named('Simulation') && !!named('Real robot')));
    const [toy, mujoco] = named('Simulation')!.querySelectorAll('[role="menuitem"]');
    assert.match(toy.textContent!, /^Toy.*\(no physics\)$/);
    assert.equal(mujoco.getAttribute('aria-disabled'), 'true');
    await act(async () => named('Simulation')!.querySelector<HTMLElement>('.ant-dropdown-menu-item-group-title')!.click());
    assert.deepEqual(picked, []);
    await act(async () => named('Real robot')!.querySelector<HTMLElement>('[role="menuitem"]')!.click());
    assert.deepEqual(picked, ['hardware']);
    await view.unmount();
});

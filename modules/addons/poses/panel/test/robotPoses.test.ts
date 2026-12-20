import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';
import { storageService } from '../storage.service.ts';

const joint = (name: string) => ({ name, currentValue: 0.3, targetValue: 0.3, minValue: 0, maxValue: 3, type: 'revolute' as const });
const pose = (id: string, joints: Record<string, number>, robot?: string) => ({ id, name: id, timestamp: 1, joints, unit: 'joint', robot });
const animation = (id: string, poseIds: string[]) => ({ id, name: id, timestamp: 1, poseIds, speed: 1, loop: false, loopCount: 0 });

test('the window lists only the poses and animations of the running robot and leaves the others stored', async () => {
    const poses = JSON.stringify([
        pose('inmoov pose', { neck_joint: 1 }, 'inmoov_urdf'),
        pose('i2 pose', { neck_joint: 1 }, 'inmoov_i2_urdf'),
        pose('old inmoov pose', { neck_joint: 1, unplugged_joint: 1 }),
        pose('old arm pose', { Rotation: 1 }),
    ]);
    const animations = JSON.stringify([
        animation('inmoov nod', ['inmoov pose', 'old inmoov pose']),
        animation('i2 nod', ['i2 pose']),
        animation('arm wave', ['old arm pose']),
    ]);
    localStorage.setItem('lucy_poses', poses);
    localStorage.setItem('lucy_animations', animations);
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    try {
        await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
        const manage = () => document.querySelector<HTMLButtonElement>('button[aria-label="Manage poses & animations"]');
        await waitFor(() => !!manage());
        await act(async () => manage()!.click());
        const named = (prefix: string) => [...document.querySelectorAll(`[aria-label^="${prefix}"]`)]
            .map((entry) => entry.getAttribute('aria-label')!.slice(prefix.length));
        await waitFor(() => named('Rename pose ').length > 0);

        assert.deepEqual(named('Rename pose '), ['inmoov pose', 'old inmoov pose']);
        assert.deepEqual(named('Edit animation '), ['inmoov nod']);
        assert.equal(localStorage.getItem('lucy_poses'), poses);
        assert.equal(localStorage.getItem('lucy_animations'), animations);
    } finally {
        await page.unmount();
        await ros.setConnection('disconnected');
    }
});

test('saving, renaming and deleting on one robot keeps the poses of the other, and a name is free again on each robot', async () => {
    const oldArmPose = pose('home', { Rotation: 1 });
    localStorage.setItem('lucy_poses', JSON.stringify([oldArmPose]));
    localStorage.setItem('lucy_animations', JSON.stringify([animation('wave', ['home'])]));

    const home = await storageService.savePose('home', [joint('neck_joint')], 'inmoov_urdf');
    assert.equal(home.name, 'home');
    assert.equal(home.robot, 'inmoov_urdf');
    assert.equal((await storageService.savePose('home', [joint('Rotation')], 'so_arm101_urdf')).name, 'home (1)');
    const other = await storageService.savePose('other', [joint('neck_joint')], 'inmoov_urdf');
    assert.equal((await storageService.renamePose(other.id, 'home')).name, 'home (1)');
    assert.equal((await storageService.saveAnimation({ name: 'wave', poseIds: [home.id, other.id] })).name, 'wave');
    assert.equal((await storageService.saveAnimation({ name: 'wave', poseIds: [other.id, home.id] })).name, 'wave (1)');
    await storageService.deletePose(home.id, true);

    assert.deepEqual(await storageService.loadPose('home'), JSON.parse(JSON.stringify(oldArmPose)));
    assert.ok(await storageService.loadAnimation('wave'));
});

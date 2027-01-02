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
import { isPoseOfRobot } from '../poseRobot.ts';
import { storageService, type SavedPose } from '../storage.service.ts';

const joint = (name: string) => ({ name, currentValue: 0.3, targetValue: 0.3, minValue: 0, maxValue: 3, type: 'revolute' as const });
const pose = (id: string, joints: string[], robot?: string): SavedPose =>
    ({ id, name: id, timestamp: 1, joints: Object.fromEntries(joints.map(name => [name, 1])), unit: 'joint', robot });
const animation = (id: string, poseIds: string[]) => ({ id, name: id, timestamp: 1, poseIds, speed: 1, loop: false, loopCount: 0 });
const store = (poses: SavedPose[], animations: ReturnType<typeof animation>[]) => {
    const saved = { lucy_poses: JSON.stringify(poses), lucy_animations: JSON.stringify(animations) };
    Object.entries(saved).forEach(([key, value]) => localStorage.setItem(key, value));
    return saved;
};

test('two robots with the same joints keep their own poses, and a pose without a robot shows on both', () => {
    const joints = ['neck_joint'];
    const named = pose('named', joints, 'inmoov_urdf');
    const unnamed = pose('unnamed', joints);

    assert.ok(isPoseOfRobot(named, 'inmoov_urdf', joints));
    assert.ok(!isPoseOfRobot(named, 'inmoov_i2_urdf', joints));
    assert.ok(isPoseOfRobot(unnamed, 'inmoov_urdf', joints));
    assert.ok(isPoseOfRobot(unnamed, 'inmoov_i2_urdf', joints));
    assert.ok(!isPoseOfRobot(unnamed, 'so_arm101_urdf', ['Rotation']));
});

test('every pose is listed while the robot is unknown', () => {
    assert.ok(isPoseOfRobot(pose('named', ['neck_joint'], 'inmoov_urdf'), '', []));
    assert.ok(isPoseOfRobot(pose('unnamed', ['neck_joint']), '', []));
});

test('the POSES button opens and closes a window with the poses and animations of the running robot, and changes nothing stored', async () => {
    const saved = store([
        pose('inmoov pose', ['neck_joint'], 'inmoov_urdf'),
        pose('i2 pose', ['neck_joint'], 'inmoov_i2_urdf'),
        pose('old inmoov pose', ['neck_joint', 'unplugged_joint']),
        pose('old arm pose', ['Rotation']),
    ], [
        animation('inmoov nod', ['inmoov pose', 'old inmoov pose']),
        animation('i2 nod', ['i2 pose']),
        animation('arm wave', ['old arm pose']),
        animation('lost pose', ['deleted']),
    ]);
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    try {
        await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
        const poses = () => document.querySelector<HTMLButtonElement>('button[aria-label="Manage poses & animations"]')!;
        const named = (prefix: string) => [...document.querySelectorAll(`[aria-label^="${prefix}"]`)]
            .map(entry => entry.getAttribute('aria-label')!.slice(prefix.length));
        await waitFor(() => !!poses());
        assert.equal(poses().getAttribute('aria-pressed'), 'false');

        await act(async () => poses().click());
        await waitFor(() => named('Rename pose ').length > 0);
        assert.equal(poses().getAttribute('aria-pressed'), 'true');
        assert.deepEqual(named('Rename pose '), ['inmoov pose', 'old inmoov pose']);
        assert.deepEqual(named('Edit animation '), ['inmoov nod', 'lost pose']);

        await act(async () => poses().click());
        await waitFor(() => named('Rename pose ').length === 0);
        assert.equal(poses().getAttribute('aria-pressed'), 'false');
        for (const [key, value] of Object.entries(saved)) assert.equal(localStorage.getItem(key), value);
    } finally {
        await page.unmount();
        await ros.setConnection('disconnected');
    }
});

test('saving, renaming and deleting a pose on one robot keeps those of the others, which may have the same name', async () => {
    const others = [pose('home', ['Rotation'], 'so_arm101_urdf'), pose('old home', ['Rotation'])];
    store(others, [animation('wave', ['home'])]);

    const home = await storageService.savePose('home', [joint('neck_joint')], 'inmoov_urdf');
    assert.equal(home.name, 'home');
    assert.equal(home.robot, 'inmoov_urdf');
    assert.equal((await storageService.savePose('home', [joint('neck_joint')], 'inmoov_urdf')).name, 'home (1)');
    const other = await storageService.savePose('other', [joint('neck_joint')], 'inmoov_urdf');
    assert.equal((await storageService.renamePose(other.id, 'old home')).name, 'old home');
    assert.equal((await storageService.renamePose(other.id, 'home')).name, 'home (2)');
    await storageService.deletePose(home.id, true);

    for (const kept of others) assert.deepEqual(await storageService.loadPose(kept.id), JSON.parse(JSON.stringify(kept)));
    assert.ok(await storageService.loadAnimation('wave'));
});

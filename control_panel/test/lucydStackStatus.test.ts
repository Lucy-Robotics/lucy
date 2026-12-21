import { test } from 'node:test';
import assert from 'node:assert/strict';
import { lucydStackStatus } from '../src/Utils/lucydStackStatus.ts';
import { panelProgress } from '../src/Utils/stackStatus.ts';
import type { InstanceUnit } from '../src/Services/lucyd/instances.ts';

const STARTING: InstanceUnit[] = [
    { name: 'core.rsp@marty_urdf', state: 'inactive', job: 'start' },
    { name: 'core.zenohd@marty_urdf', state: 'active' },
    { name: 'gazebo.control@marty_urdf', state: 'inactive' },
];

test('the progress names the units lucyd starts, those already up first', () => {
    const status = lucydStackStatus('marty_urdf', { units: STARTING, ready: false, failed: [] }, null);
    const progress = panelProgress(status, true);
    assert.deepEqual(progress.titles, ['Connecting to the ROS bridge', 'core.zenohd', 'core.rsp']);
    assert.equal(progress.titles[progress.current], 'core.rsp');
    assert.equal(progress.counter, '2/2');
});

test('an instance without a unit under way waits for lucyd', () => {
    const status = lucydStackStatus('marty_urdf', { units: [STARTING[2]], ready: false, failed: [] }, null);
    assert.deepEqual([status.status, status.index, status.label], ['loading', 0, 'Waiting for lucyd']);
});

test('a ready instance runs, unless its start failed', () => {
    const stack = { units: STARTING, ready: true, failed: [] };
    assert.equal(lucydStackStatus('marty_urdf', stack, null).ready, true);
    assert.deepEqual(lucydStackStatus('marty_urdf', stack, 'refused'), {
        robot: 'marty_urdf', status: 'crashed', ready: false, index: 0, total: 0, label: 'refused',
    });
});

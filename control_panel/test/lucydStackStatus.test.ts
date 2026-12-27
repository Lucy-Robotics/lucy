import { test } from 'node:test';
import assert from 'node:assert/strict';
import { lucydStackStatus } from '../src/Utils/lucydStackStatus.ts';

test('an instance is loading until its robot is up', () => {
    assert.equal(lucydStackStatus('marty_urdf', { ready: false, failed: [] }, null).status, 'loading');
});

test('a ready instance runs, unless its start failed', () => {
    const stack = { ready: true, failed: [] };
    assert.equal(lucydStackStatus('marty_urdf', stack, null).ready, true);
    assert.deepEqual(lucydStackStatus('marty_urdf', stack, 'refused'), {
        robot: 'marty_urdf', status: 'crashed', ready: false, label: 'refused',
    });
});

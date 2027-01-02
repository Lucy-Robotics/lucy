import { test } from 'node:test';
import assert from 'node:assert/strict';
import { lucydStackStatus } from '../src/Utils/lucydStackStatus.ts';

test('an instance is loading until its robot is up', () => {
    assert.equal(lucydStackStatus('marty_urdf', { ready: false, failed: [] }).status, 'loading');
});

test('a ready instance runs', () => {
    assert.equal(lucydStackStatus('marty_urdf', { ready: true, failed: [] }).ready, true);
});

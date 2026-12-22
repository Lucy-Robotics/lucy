import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isServiceMissing, retryWhileServiceMissing } from '../src/Services/ros/serviceStartup.ts';

const MISSING = new Error('Service /config/get does not exist');

function clock() {
    let t = 0;
    const waits: number[] = [];
    return {
        waits,
        now: () => t,
        sleep: async (ms: number) => {
            waits.push(ms);
            t += ms;
        },
    };
}

test("rosbridge's missing-service answer is recognised, other failures are not", () => {
    assert.equal(isServiceMissing(MISSING), true);
    assert.equal(isServiceMissing('Service /lucy_calibration/identity does not exist'), true);
    assert.equal(isServiceMissing(new Error('Service /config/get timed out after 45000ms')), false);
    assert.equal(isServiceMissing(new Error('ROS bridge is not connected.')), false);
});

test('a service rosbridge does not see yet is waited for', async () => {
    const c = clock();
    let calls = 0;
    const result = await retryWhileServiceMissing(async () => {
        calls += 1;
        if (calls < 4) throw MISSING;
        return 'config';
    }, c);
    assert.equal(result, 'config');
    assert.deepEqual(c.waits, [250, 500, 1000]);
});

test('other failures are reported at once', async () => {
    const c = clock();
    const failure = new Error('bad yaml');
    await assert.rejects(retryWhileServiceMissing(async () => { throw failure; }, c), failure);
    assert.deepEqual(c.waits, []);
});

test('a service still missing after the grace period is reported', async () => {
    const c = clock();
    await assert.rejects(
        retryWhileServiceMissing(async () => { throw MISSING; }, { ...c, graceMs: 5_000 }),
        MISSING,
    );
    assert.ok(c.now() <= 5_000);
    assert.ok(c.waits.length > 0);
});

test('no retry once the answer is no longer wanted', async () => {
    const c = clock();
    await assert.rejects(
        retryWhileServiceMissing(async () => { throw MISSING; }, { ...c, stillWanted: () => false }),
        MISSING,
    );
    assert.deepEqual(c.waits, []);
});

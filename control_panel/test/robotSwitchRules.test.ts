import { test } from 'node:test';
import assert from 'node:assert/strict';
import { switchBlockedReason } from '../src/Utils/robotSwitchRules.ts';

test('the robot can be switched only while nobody controls it', () => {
    assert.equal(switchBlockedReason('none'), null);
    assert.match(switchBlockedReason('self')!, /Turn CONTROL off/);
    assert.match(switchBlockedReason('other')!, /Another client/);
});

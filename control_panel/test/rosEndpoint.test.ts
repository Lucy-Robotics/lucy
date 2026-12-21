import assert from 'node:assert/strict';
import { test } from 'node:test';
import { apiRosUrl } from '../src/Services/ros/rosEndpoint.ts';

test('the panel dials the API bridge of its own origin', () => {
    assert.equal(apiRosUrl({ protocol: 'https:', host: 'lucy.local:4004' }), 'wss://lucy.local:4004/api/ros');
    assert.equal(apiRosUrl({ protocol: 'http:', host: 'pi:4004' }), 'ws://pi:4004/api/ros');
});

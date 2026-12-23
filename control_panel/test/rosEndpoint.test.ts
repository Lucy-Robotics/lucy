import assert from 'node:assert/strict';
import { test } from 'node:test';
import { apiBasePath, apiRosUrl, robotStreamUrl } from '../src/Services/ros/rosEndpoint.ts';

test('the panel dials the API bridge of its own origin', () => {
    assert.equal(apiRosUrl({ protocol: 'https:', host: 'lucy.local:4004' }), 'wss://lucy.local:4004/api/ros');
    assert.equal(apiRosUrl({ protocol: 'http:', host: 'pi:4004' }), 'ws://pi:4004/api/ros');
});

test('the robot stream goes to the lucy_api the ROS bridge is on', () => {
    const location = { protocol: 'http:', host: 'pi:4004' };
    assert.equal(robotStreamUrl('ws://pi:4004/api-port/21001/ros', location), 'ws://pi:4004/api-port/21001/robot/stream');
    assert.equal(robotStreamUrl('ws://pi:4004/api/ros', location), 'ws://pi:4004/api/robot/stream');
    assert.equal(apiBasePath('ws://other:9180/ros'), '/api');
});

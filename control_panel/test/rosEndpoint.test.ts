import assert from 'node:assert/strict';
import { test } from 'node:test';
import { apiRosUrl, reachableUrl, rosbridgeUrl, withoutLegacyOrigin } from '../src/Services/ros/rosEndpoint.ts';

const HERE = { protocol: 'https:', host: 'lucy.local:4004' };

function reachableOnly(...up: string[]) {
    const probed: string[] = [];
    const reachable = async (url: string) => {
        probed.push(url);
        return up.includes(url);
    };
    return { probed, reachable };
}

test('the panel dials the API bridge of its own origin', () => {
    assert.equal(apiRosUrl(HERE), 'wss://lucy.local:4004/api/ros');
    assert.equal(rosbridgeUrl({ protocol: 'http:', host: 'pi:4004' }), 'ws://pi:4004/rosbridge');
});

test('a saved rosbridge address of this origin moves to the API bridge', () => {
    assert.equal(withoutLegacyOrigin('wss://lucy.local:4004/rosbridge', HERE), 'wss://lucy.local:4004/api/ros');
    assert.equal(withoutLegacyOrigin('ws://10.0.0.2:9090', HERE), 'ws://10.0.0.2:9090');
});

test('the API bridge is used when it answers', async () => {
    const { probed, reachable } = reachableOnly(apiRosUrl(HERE), rosbridgeUrl(HERE));
    assert.equal(await reachableUrl(apiRosUrl(HERE), HERE, reachable), apiRosUrl(HERE));
    assert.deepEqual(probed, [apiRosUrl(HERE)]);
});

test('rosbridge takes over when the API is not running', async () => {
    const { reachable } = reachableOnly(rosbridgeUrl(HERE));
    assert.equal(await reachableUrl(apiRosUrl(HERE), HERE, reachable), rosbridgeUrl(HERE));
});

test('a custom address gets no fallback', async () => {
    const { probed, reachable } = reachableOnly(rosbridgeUrl(HERE));
    assert.equal(await reachableUrl('ws://10.0.0.2:9090', HERE, reachable), null);
    assert.deepEqual(probed, ['ws://10.0.0.2:9090']);
});

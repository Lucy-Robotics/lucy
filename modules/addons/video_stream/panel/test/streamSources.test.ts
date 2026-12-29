import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installedSources, streamName, streamSourcesFromHardwareYaml } from '../streamSourcesFromHardwareYaml.ts';

const doc = {
    cameras: [
        { id: 'front_camera', name: 'OAK', topic: '/oak/rgb/image_raw', compressed_topic: '/oak/rgb/image_raw/compressed', module: 'oak_camera' },
        { id: 'usb_camera', name: 'USB camera', topic: '/ext_camera/jpg', compressed_topic: '/ext_camera/jpg' },
    ],
};

test('a camera of an addon that is not installed is not listed', () => {
    const sources = streamSourcesFromHardwareYaml(doc);
    assert.deepEqual(installedSources(sources, ['core', 'video_stream']).map((s) => s.name), ['USB camera']);
    assert.deepEqual(installedSources(sources, ['video_stream', 'oak_camera']).map((s) => s.name), ['OAK', 'USB camera']);
});

test('every camera is listed while the installed addons are not known yet', () => {
    assert.equal(installedSources(streamSourcesFromHardwareYaml(doc), undefined).length, 2);
});

test('an undeclared stream is named after its first topic part', () => {
    assert.equal(streamName('/device_camera/jpg'), 'Device camera');
});

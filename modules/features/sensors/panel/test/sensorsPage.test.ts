import '../../../../../control_panel/test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FEATURE_PAGES } from '@panel/features/panelFeatures.ts';
import { sensorSourcesFromHardwareYaml } from '../sensorSourcesFromHardwareYaml.ts';

test('the sensors feature adds its page to the header navigation', () => {
    assert.deepEqual(FEATURE_PAGES.map(({ path, label }) => [path, label]), [['/sensors', 'SENSORS']]);
});

test('pressure sensors are read from the hardware YAML in virtual pin order', () => {
    const sources = sensorSourcesFromHardwareYaml({
        boards: { left: { topic_sensors: 'sensors/left_arm' } },
        sensors: [
            { id: 'left_index_pressure', type: 'pressure', board: 'left', virtual_pin: 2 },
            { id: 'left_thumb_pressure', type: 'pressure', board: 'left', virtual_pin: 1 },
            { id: 'left_temp', type: 'temperature', board: 'left', virtual_pin: 0 },
        ],
    });
    assert.deepEqual(sources.map(({ name, topic, arrayIndex }) => [name, topic, arrayIndex]), [
        ['Left Index Pressure', '/sensors/left_arm', 1],
        ['Left Thumb Pressure', '/sensors/left_arm', 0],
    ]);
});

import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    formatReading,
    isLive,
    parseBoardSensors,
} from '../src/features/hardwareConfiguration/boards/sensorsModel.ts';

const message = {
    joint_names: ['head_neck', 'rp2040_torso_head_sensors'],
    interface_values: [
        { interface_names: ['position'], values: [0.5] },
        {
            interface_names: [
                'input_0', 'input_1', 'input_2', 'input_3', 'input_4', 'input_5',
                'voltage', 'current', 'temperature',
            ],
            values: [0.5, null, 2, 2.5, 3, 3.3, 6.25, 0.75, 31.5],
        },
    ],
};

test('only joints ending in _sensors become boards', () => {
    assert.deepEqual(Object.keys(parseBoardSensors(message)), ['rp2040_torso_head']);
});

test('readings are matched by interface name, not by position', () => {
    const swapped = structuredClone(message);
    swapped.interface_values[1].interface_names.reverse();
    swapped.interface_values[1].values.reverse();
    assert.deepEqual(parseBoardSensors(swapped), parseBoardSensors(message));
});

test('values arrive as inputs, supply voltage, current and temperature', () => {
    const sensors = parseBoardSensors(message).rp2040_torso_head;
    assert.deepEqual(sensors.inputs, [0.5, null, 2, 2.5, 3, 3.3]);
    assert.equal(sensors.voltage, 6.25);
    assert.equal(sensors.current, 0.75);
    assert.equal(sensors.temperature, 31.5);
});

test('NaN and null from the bridge both mean no data', () => {
    const empty = structuredClone(message);
    empty.interface_values[1].values = [NaN, null, NaN, NaN, NaN, NaN, NaN, NaN, NaN];
    const sensors = parseBoardSensors(empty).rp2040_torso_head;
    assert.equal(isLive(sensors), false);
    assert.equal(formatReading(sensors.voltage, 'V'), 'no data');
});

test('a board with one reading is live', () => {
    assert.equal(isLive(parseBoardSensors(message).rp2040_torso_head), true);
    assert.equal(isLive(undefined), false);
});

test('a malformed message yields no boards instead of throwing', () => {
    assert.deepEqual(parseBoardSensors({}), {});
    assert.deepEqual(parseBoardSensors(null), {});
});

test('readings are formatted with a unit', () => {
    assert.equal(formatReading(6.254, 'V'), '6.25 V');
    assert.equal(formatReading(31.5, '°C', 1), '31.5 °C');
});

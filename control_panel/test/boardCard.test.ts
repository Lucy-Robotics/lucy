import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { BoardSensorsCard } from '../src/features/hardwareConfiguration/boards/BoardSensorsCard.tsx';
import { BoardCard } from '../src/features/hardwareConfiguration/boards/BoardCard.tsx';
import {
    listBoards,
    withRowEnabled,
    withRowSlot,
    withSerial,
    type HardwareDoc,
} from '../src/features/hardwareConfiguration/boards/boardsModel.ts';
import type { DetectedBoard } from '../src/features/hardwareConfiguration/boards/detectedBoards.ts';
import type { BoardsEditor } from '../src/features/hardwareConfiguration/boards/useBoardsEditor.ts';
import { parseBoardSensors } from '../src/features/hardwareConfiguration/boards/sensorsModel.ts';

const torso = (): HardwareDoc => ({
    firmware: { source_dir: 'backends/hardware', build_dir: 'build/firmware' },
    boards: {
        torso: {
            serial_id: '',
            firmware_target: 'pico_micro_ros_torso',
            buses: [
                { id: 'internal', kind: 'internal_pwm', channels: 18 },
                { id: 'pca0', kind: 'i2c_pca9685', address: 0x40, frequency_hz: 50 },
            ],
        },
    },
    actuators: [
        { id: 'head_neck', board: 'torso', physical_pin: 11, servo_type: '270', enabled: false },
        { id: 'eyelid', board: 'torso', bus: 'pca0', channel: 1, servo_type: '180', enabled: false },
    ],
});

const editorFor = (doc: HardwareDoc, overrides: Partial<BoardsEditor> = {}): BoardsEditor => ({
    doc,
    appliedDoc: doc,
    configName: 'inmoov_i2',
    loadError: '',
    dirty: false,
    stage: 'idle',
    detail: '',
    steps: [],
    edit: () => {},
    reload: () => {},
    apply: async () => {},
    ...overrides,
});

const render = (
    doc: HardwareDoc,
    overrides: Partial<BoardsEditor> = {},
    sensors?: ReturnType<typeof parseBoardSensors>,
    detected: DetectedBoard[] = [],
) =>
    renderToStaticMarkup(
        React.createElement(BoardCard, {
            board: listBoards(doc)[0],
            editor: editorFor(doc, overrides),
            sensorsView: React.createElement(BoardSensorsCard, { sensors: sensors?.torso }),
            detected,
        }),
    );

test('the card shows the board, its joints and that nothing is detected', () => {
    const html = render(torso());
    assert.match(html, /Board not detected/);
    assert.match(html, /head_neck/);
    assert.match(html, /eyelid/);
    assert.match(html, /Sensors not exported by the running robot/);
});

test('the card offers the servo setup wizard with its three steps', () => {
    const html = render(torso());
    assert.match(html, /Servo setup/);
    for (const step of ['Joint', 'Adjust', 'Save']) assert.match(html, new RegExp(step));
    assert.doesNotMatch(html, /Jog|Widen reach|Mark minimum/);
    assert.match(html, /Choose the joint to set up/);
});

test('the rows table lets the servo type be changed to 180, 270 or 300', () => {
    const html = render(torso());
    assert.match(html, /aria-label="Servo type of head_neck"/);
    for (const type of ['180', '270', '300']) assert.match(html, new RegExp(`<option[^>]*value="${type}"`));
});

test('a board running with the chosen serial is shown as connected', () => {
    const detected = [{ kind: 'rp2040_running', serial: 'TORSO01', label: 'RP2040 board TORSO01', location: '/dev/ttyACM0' }];
    assert.match(render(withSerial(torso(), 'torso', 'TORSO01'), {}, undefined, detected), /Board connected/);
});

test('a board waiting in BOOTSEL is offered as a new board for its first flash', () => {
    const detected = [{ kind: 'rp2040_bootsel', serial: '', label: 'New RP2040 board', location: '/media/u/RPI-RP2' }];
    assert.match(render(torso(), {}, undefined, detected), /New board ready for its first flash/);
});

test('two enabled joints on one pad are reported as a conflict', () => {
    const doc = withRowEnabled(
        withRowEnabled(withRowSlot(torso(), 'eyelid', 'internal', 11), 'head_neck', true),
        'eyelid',
        true,
    );
    assert.match(render(doc), /eyelid and head_neck both use internal 11/);
});

test('live sensor readings are shown with their units', () => {
    const sensors = parseBoardSensors({
        joint_names: ['torso_sensors'],
        interface_values: [
            {
                interface_names: ['voltage', 'current', 'temperature'],
                values: [6.25, 0.75, 31.5],
            },
        ],
    });
    const html = render(torso(), {}, sensors);
    assert.match(html, /Board reporting/);
    assert.match(html, /6\.25 V/);
    assert.match(html, /0\.75 A/);
    assert.match(html, /31\.5 °C/);
});

test('a successful run names the UF2 to copy in BOOTSEL', () => {
    const html = render(torso(), { stage: 'done', detail: 'Built' });
    assert.match(html, /modules\/backends\/hardware\/build\/firmware\/pico_micro_ros_torso\.uf2/);
});

test('a failed run shows the failure', () => {
    assert.match(render(torso(), { stage: 'failed', detail: 'missing generated board config' }), /missing generated board config/);
});

test('the PCA9685 note is a short count, with the joints only in the tooltip', () => {
    const html = render(torso());
    assert.match(html, /PCA9685 in use by 1 joint</);
    assert.match(html, /title="eyelid is mapped to pca0 channel 1"/);
    assert.doesNotMatch(html, /stays while joints use it/);
});

import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    connectedState,
    generatedSerial,
    parseDetectedBoards,
    serialFor,
    supportedBoards,
    withAutoSerial,
} from '../src/features/hardwareConfiguration/boards/detectedBoards.ts';

const running = { kind: 'rp2040_running', serial: 'E660', label: 'RP2040 board E660', location: '/dev/ttyACM0' };
const bootsel = { kind: 'rp2040_bootsel', serial: '', label: 'New board', location: '/media/u/RPI-RP2' };
const mega = { kind: 'arduino_mega', serial: 'M1', label: 'Mega', location: '/dev/ttyACM1' };

test('the service reply arrays become one board per index', () => {
    const boards = parseDetectedBoards({
        kinds: ['rp2040_running', 'rp2040_bootsel'],
        serials: ['E660', ''],
        labels: ['a', 'b'],
        locations: ['/dev/ttyACM0', '/media/RPI-RP2'],
    });
    assert.deepEqual(boards.map((board) => [board.kind, board.serial, board.location]), [
        ['rp2040_running', 'E660', '/dev/ttyACM0'],
        ['rp2040_bootsel', '', '/media/RPI-RP2'],
    ]);
    assert.deepEqual(parseDetectedBoards({}), []);
});

test('only RP2040 boards can be picked for a Servo2040 board', () => {
    assert.deepEqual(supportedBoards([running, bootsel, mega]), [running, bootsel]);
});

test('a running board keeps its serial and a new board gets a generated one', () => {
    assert.equal(serialFor(running, 'rp2040_torso_head'), 'E660');
    assert.equal(serialFor(bootsel, 'rp2040_torso_head'), 'lucy-rp2040-torso-head');
    assert.equal(generatedSerial('rp2040_torso_head'), 'lucy-rp2040-torso-head');
});

test('an empty serial is filled in automatically and an existing one is kept', () => {
    const doc = { boards: { torso: { serial_id: '', buses: [] } } };
    assert.equal(withAutoSerial(doc, 'torso').boards?.torso.serial_id, 'lucy-torso');
    const set = { boards: { torso: { serial_id: 'E660', buses: [] } } };
    assert.equal(withAutoSerial(set, 'torso'), set);
});

test('the connection state tells a connected, a new and an absent board apart', () => {
    assert.equal(connectedState([running], 'E660'), 'connected');
    assert.equal(connectedState([bootsel], 'lucy-torso'), 'new-board');
    assert.equal(connectedState([running], 'OTHER'), 'absent');
    assert.equal(connectedState([], ''), 'absent');
});

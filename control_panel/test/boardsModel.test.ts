import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    boardRows,
    hasPca,
    listBoards,
    missingSerial,
    pcaRemovalBlockers,
    sharedSliceWarnings,
    slotConflicts,
    slotCount,
    uf2Path,
    withoutPca,
    withPca,
    withRowEnabled,
    withRowSlot,
    withSerial,
} from '../src/features/hardwareConfiguration/boards/boardsModel.ts';

const doc = () => ({
    boards: {
        legacy: { serial_id: '', board_class: 'internal_servo_only' },
        torso: {
            serial_id: '',
            buses: [{ id: 'internal', kind: 'internal_pwm', channels: 18 }],
        },
    },
    actuators: [
        { id: 'neck', board: 'torso', physical_pin: 11, servo_type: '270', enabled: false },
        { id: 'jaw', board: 'torso', physical_pin: 12, servo_type: '180', enabled: false },
        { id: 'lid', board: 'torso', bus: 'pca0', channel: 1, servo_type: '180', enabled: false },
        { id: 'arm', board: 'legacy', physical_pin: 1, servo_type: '180', enabled: true },
    ],
});

test('only boards that declare buses are listed', () => {
    assert.deepEqual(listBoards(doc()).map((board) => board.id), ['torso']);
});

test('rows keep their pad on the internal bus and their channel on a PCA bus', () => {
    const rows = boardRows(doc(), 'torso');
    assert.deepEqual(rows.map((row) => [row.id, row.bus, row.slot]), [
        ['neck', 'internal', 11],
        ['jaw', 'internal', 12],
        ['lid', 'pca0', 1],
    ]);
});

test('adding a PCA9685 declares the bus with the address and 50 Hz', () => {
    const next = withPca(doc(), 'torso', 0x41);
    const board = listBoards(next)[0];
    assert.ok(hasPca(board));
    assert.equal(board.buses[1].address, 0x41);
    assert.equal(next.boards.torso.buses[1].frequency_hz, 50);
    assert.equal(slotCount(board, 'pca0'), 16);
});

test('adding a PCA9685 twice only changes its address', () => {
    const next = withPca(withPca(doc(), 'torso', 0x40), 'torso', 0x42);
    assert.equal(next.boards.torso.buses.length, 2);
    assert.equal(next.boards.torso.buses[1].address, 0x42);
});

test('the input document is never mutated', () => {
    const original = doc();
    withPca(original, 'torso', 0x40);
    withRowEnabled(original, 'neck', true);
    withSerial(original, 'torso', 'ABC');
    assert.deepEqual(original, doc());
});

test('removing the PCA9685 is refused while a row still uses it', () => {
    const withBus = withPca(doc(), 'torso', 0x40);
    assert.deepEqual(pcaRemovalBlockers(withBus, 'torso'), ['lid is mapped to pca0 channel 1']);
    assert.throws(() => withoutPca(withBus, 'torso'), /lid is mapped to pca0 channel 1/);
});

test('removing an unused PCA9685 leaves only the internal bus', () => {
    const base = doc();
    base.actuators = base.actuators.filter((row) => row.bus !== 'pca0');
    const next = withoutPca(withPca(base, 'torso', 0x40), 'torso');
    assert.deepEqual(listBoards(next)[0].buses.map((bus) => bus.id), ['internal']);
});

test('moving a row to a PCA channel drops its pad, and back drops its channel', () => {
    const toPca = withRowSlot(doc(), 'neck', 'pca0', 5);
    const moved = toPca.actuators[0];
    assert.equal(moved.bus, 'pca0');
    assert.equal(moved.channel, 5);
    assert.equal('physical_pin' in moved, false);
    const back = withRowSlot(toPca, 'neck', 'internal', 3).actuators[0];
    assert.equal(back.physical_pin, 3);
    assert.equal('bus' in back, false);
    assert.equal('channel' in back, false);
});

test('enabling rows on the same slot is reported once for the pair', () => {
    let next = withRowSlot(doc(), 'jaw', 'internal', 11);
    assert.deepEqual(slotConflicts(next, 'torso'), []);
    next = withRowEnabled(withRowEnabled(next, 'neck', true), 'jaw', true);
    assert.deepEqual(slotConflicts(next, 'torso'), ['jaw and neck both use internal 11']);
});

test('the same channel on two buses is not a conflict', () => {
    let next = withRowSlot(doc(), 'jaw', 'pca0', 2);
    next = withRowSlot(next, 'neck', 'internal', 2);
    next = withRowEnabled(withRowEnabled(next, 'neck', true), 'jaw', true);
    assert.deepEqual(slotConflicts(next, 'torso'), []);
});

test('an enabled row on pad 17 or 18 warns about the shared PWM slice', () => {
    const next = withRowEnabled(withRowSlot(doc(), 'neck', 'internal', 17), 'neck', true);
    const [warning] = sharedSliceWarnings(next, 'torso');
    assert.match(warning, /neck \(pad 17\)/);
    assert.deepEqual(sharedSliceWarnings(withRowEnabled(next, 'neck', false), 'torso'), []);
});

test('the UF2 of a board sits in the firmware build directory under its target name', () => {
    const base = {
        ...doc(),
        firmware: { source_dir: 'backends/hardware', build_dir: 'build/firmware' },
    };
    Object.assign(base.boards.torso, { firmware_target: 'pico_micro_ros_torso' });
    assert.equal(
        uf2Path(base, 'torso'),
        'modules/backends/hardware/build/firmware/pico_micro_ros_torso.uf2',
    );
});

test('a board without a serial id is reported so the build is not silently skipped', () => {
    const board = listBoards(doc())[0];
    assert.equal(missingSerial(board), true);
    assert.equal(missingSerial(listBoards(withSerial(doc(), 'torso', 'TORSO01'))[0]), false);
});

test('the serial id is trimmed', () => {
    assert.equal(withSerial(doc(), 'torso', '  E66058  ').boards.torso.serial_id, 'E66058');
});

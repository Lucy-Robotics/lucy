import { test } from 'node:test';
import assert from 'node:assert/strict';
import { calibrationTeaser } from '../src/features/hardwareConfiguration/calibration/calibrationTeaser.ts';

test('a supported robot on real hardware keeps the wizard', () => {
    assert.equal(calibrationTeaser('SO-ARM101', true, false), null);
});

test('a supported robot without real hardware is told to restart on the Hardware backend', () => {
    assert.deepEqual(calibrationTeaser('SO-ARM101', true, true), {
        kind: 'needs-real-hardware',
        message: 'To calibrate your own SO-ARM101, restart the stack on the Hardware backend',
    });
});

test('a robot without interactive calibration is told it is coming soon', () => {
    assert.deepEqual(calibrationTeaser('InMoov', false, false), {
        kind: 'coming-soon',
        message: 'Calibration is coming soon for your InMoov !',
    });
});

test('coming soon wins over the hardware mode on an unsupported robot', () => {
    assert.equal(calibrationTeaser('InMoov i2', false, true)?.kind, 'coming-soon');
});

test('an unnamed robot package still gets a readable teaser', () => {
    assert.match(calibrationTeaser('', false, false)!.message, /your robot !$/);
});

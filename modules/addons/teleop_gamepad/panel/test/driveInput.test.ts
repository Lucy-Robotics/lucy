import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { Controls } from '../bindings.ts';
import { rampDrive, REST, type DriveKey } from '../driveKeys.ts';
import { padFractions } from '../drivePad.ts';
import { joyFromGamepad, type GamepadSnapshot } from '../joyFromGamepad.ts';
import { commandFromJoy, joyFromFractions, releasedJoy } from '../panelJoy.ts';

const CONTROLS: Controls = {
    deadman: 5,
    throttle: { axis: 1, invert: false, deadzone: 0.05 },
    steering: { axis: 3, invert: false, deadzone: 0.05 },
    speed_up: 3,
    speed_down: 2,
    stop: 1,
    navigation_toggle: null,
};
const LIMITS = { max_speed: 2, max_steering: 0.34, speed_scale: 0.5 };
const close = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} != ${expected}`);

function pad(mapping: string, axes: number[], pressed: Record<number, number> = {}): GamepadSnapshot {
    return {
        mapping,
        axes,
        buttons: Array.from({ length: 17 }, (_, i) => ({ pressed: (pressed[i] ?? 0) > 0.5, value: pressed[i] ?? 0 })),
    };
}

test('a standard Xbox pad maps to joy_node order and signs', () => {
    const joy = joyFromGamepad(pad('standard', [0, -1, 1, 0], { 5: 1, 7: 1, 8: 1, 14: 1 }), 'xbox');
    assert.deepEqual(joy.axes, [0, 1, 1, -1, 0, -1, 1, 0]);
    assert.deepEqual(joy.buttons, [0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0]);
});

test('PlayStation pads swap the top and left face buttons like hid-playstation', () => {
    const joy = joyFromGamepad(pad('standard', [0, 0, 0, 0], { 3: 1, 6: 1 }), 'playstation');
    assert.equal(joy.buttons.length, 13);
    assert.deepEqual(joy.buttons.slice(0, 8), [0, 0, 1, 0, 0, 0, 1, 0]);
});

test('a pad without the standard mapping passes its raw indices', () => {
    const joy = joyFromGamepad({ mapping: '', axes: [0.5, -0.25], buttons: [{ pressed: true, value: 1 }] }, 'xbox');
    assert.deepEqual(joy, { axes: [0.5, -0.25], buttons: [1] });
});

test('keyboard throttle reaches full in 0.6 s and steering in 0.25 s', () => {
    const keys = new Set<DriveKey>(['forward', 'left']);
    const half = rampDrive(REST, keys, 0.3);
    close(half.throttle, 0.5);
    close(half.steering, 1);
    close(rampDrive(half, keys, 0.3).throttle, 1);
});

test('releasing or reversing the throttle drops it to 0 at once, steering ramps back', () => {
    const full = { throttle: 1, steering: -1 };
    const released = rampDrive(full, new Set(), 0.1);
    assert.equal(released.throttle, 0);
    close(released.steering, -0.6);
    close(rampDrive(full, new Set<DriveKey>(['reverse']), 0.06).throttle, -0.1);
});

test('the pad maps up to forward and left to a left turn, clamped', () => {
    const rect = { left: 100, top: 100, width: 200, height: 200 };
    assert.deepEqual(padFractions(rect, 200, 200), { throttle: 0, steering: 0 });
    assert.deepEqual(padFractions(rect, 200, 100), { throttle: 1, steering: 0 });
    assert.deepEqual(padFractions(rect, 150, 250), { throttle: -0.5, steering: 0.5 });
    assert.deepEqual(padFractions(rect, 0, 500), { throttle: -1, steering: 1 });
});

test('fractions become a Joy message the node reads back as the same command', () => {
    const inverted = { ...CONTROLS, throttle: { ...CONTROLS.throttle, invert: true } };
    const joy = joyFromFractions(inverted, { throttle: 0.5, steering: -1 });
    assert.equal(joy.buttons[5], 1);
    assert.equal(joy.axes[1], -0.5);
    const command = commandFromJoy(joy, inverted, LIMITS);
    close(command.speed, 0.5);
    close(command.steering, -0.34);
});

test('a released Joy message drives nothing', () => {
    assert.deepEqual(commandFromJoy(releasedJoy(CONTROLS), CONTROLS, LIMITS), { speed: 0, steering: 0 });
});

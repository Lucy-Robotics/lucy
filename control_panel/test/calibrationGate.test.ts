import { test } from 'node:test';
import assert from 'node:assert/strict';
import { armUnreachable, blockingChecks, calibrationBlocked, controlUnavailableReason, followerMissing, portLost } from '../src/features/hardwareConfiguration/calibration/calibrationGate.ts';
import { parseStatus, type HealthCheck } from '../src/features/hardwareConfiguration/calibration/calibrationModel.ts';

const check = (id: string, ok: boolean, required = true): HealthCheck => ({ id, required, ok, label: id });
const green = [check('firmware', true), check('adapter', true), check('control_lock', true), check('load', true, false)];

test('every phase of a running calibration is blocked by a failing required check', () => {
    const unplugged = [check('firmware', true), check('adapter', false)];
    for (const phase of ['idle', 'mid_pose', 'joints', 'review'] as const) {
        assert.equal(calibrationBlocked(phase, unplugged), true, phase);
        assert.deepEqual(blockingChecks(phase, unplugged).map((c) => c.id), ['adapter'], phase);
    }
});

test('a fully green checklist blocks nothing', () => {
    for (const phase of ['idle', 'mid_pose', 'joints', 'review'] as const) {
        assert.equal(calibrationBlocked(phase, green), false, phase);
    }
});

test('a failing optional check is advice, not a block', () => {
    assert.equal(calibrationBlocked('joints', [check('firmware', true), check('load', false, false)]), false);
});

test('no reported checks yet blocks, so start waits for the first status', () => {
    assert.equal(calibrationBlocked('idle', []), true);
});

test('the control lock is not asked for before starting, but is during the session', () => {
    const unlocked = [check('firmware', true), check('control_lock', false)];
    assert.equal(calibrationBlocked('idle', unlocked), false);
    assert.equal(calibrationBlocked('mid_pose', unlocked), true);
    assert.equal(calibrationBlocked('joints', unlocked), true);
});

test('activating and the recovery screen are never gated on the arm', () => {
    const dead = [check('firmware', false), check('adapter', false)];
    for (const phase of ['recovery', 'applied', 'verify_drive', 'unsupported'] as const) {
        assert.equal(calibrationBlocked(phase, dead), false, phase);
        assert.deepEqual(blockingChecks(phase, dead), [], phase);
    }
});

test('Take control is unavailable while the calibration refuses the follower', () => {
    const identity = (state: string, control_allowed: boolean) => ({
        state, adapter_serial: 'S', matched_config: '', config_active: false, control_allowed,
        message: 'New calibration found on the robot',
    });
    assert.equal(controlUnavailableReason('', identity('offsets_differ', false)), 'New calibration found on the robot');
    assert.equal(controlUnavailableReason('arm silent', identity('offsets_differ', false)), 'arm silent');
    assert.equal(controlUnavailableReason('', identity('simulated', true)), '');
    assert.equal(controlUnavailableReason('', identity('unsupported', false)), '');
    assert.equal(controlUnavailableReason('', null), '');
});

test('a lost USB port is offered Find port, a dead bus is unreachable but keeps its port', () => {
    const identity = (state: string) => ({
        state, adapter_serial: '', matched_config: '', config_active: false, control_allowed: false, message: '',
    });
    for (const state of ['no_adapter', 'selected_missing', 'open_failed', 'unreachable']) {
        assert.equal(portLost(identity(state)), true, state);
        assert.equal(armUnreachable(identity(state)), true, state);
    }
    assert.equal(portLost(identity('bus_dead')), false);
    assert.equal(armUnreachable(identity('bus_dead')), true);
    for (const state of ['ambiguous', 'no_binding', 'offsets_differ', 'match']) {
        assert.equal(armUnreachable(identity(state)), false, state);
    }
    assert.equal(armUnreachable(null), false);
});

test('only a robot that has a follower to find can miss it, so InMoov keeps its colours', () => {
    const missing = (status: object) => followerMissing(parseStatus(JSON.stringify(status))!);
    const arm = { serial: 'SIMULATED', port: '/dev/null', open: true, role: '', preset: '', state: 'simulated' };
    assert.equal(missing({ phase: 'unsupported' }), false);
    assert.equal(missing({ phase: 'idle', arms: [] }), true);
    assert.equal(missing({ phase: 'idle', arms: [{ ...arm, open: false }] }), true);
    assert.equal(missing({ phase: 'idle', arms: [arm] }), false);
});

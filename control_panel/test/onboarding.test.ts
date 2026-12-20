import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    hasGuidedBoards,
    isSettling,
    needsFirstSetup,
    type SettleState,
    type OnboardingState,
} from '../src/features/hardwareConfiguration/boards/onboarding.ts';

const busBoards = { boards: { torso: { buses: [{ id: 'internal', kind: 'internal_pwm' }] } } };
const arm = { boards: { arm: { board_class: 'internal_servo_only' } } };

const state = (overrides: Partial<OnboardingState> = {}): OnboardingState => ({
    hardwareBackend: true,
    loaded: true,
    doc: busBoards,
    activeName: 'inmoov_i2',
    flashedName: '',
    alreadyShown: false,
    ...overrides,
});

test('real hardware with nothing flashed opens the configuration page', () => {
    assert.equal(needsFirstSetup(state()), true);
});

test('a flashed preset that is not the active one still needs setup', () => {
    assert.equal(needsFirstSetup(state({ flashedName: 'old_preset' })), true);
});

test('the active preset being the flashed one needs no setup', () => {
    assert.equal(needsFirstSetup(state({ flashedName: 'inmoov_i2' })), false);
});

test('mock, simulation or an unknown backend never routes', () => {
    assert.equal(needsFirstSetup(state({ hardwareBackend: false })), false);
});

test('nothing happens before the active config has loaded', () => {
    assert.equal(needsFirstSetup(state({ loaded: false })), false);
});

test('it only routes once per session', () => {
    assert.equal(needsFirstSetup(state({ alreadyShown: true })), false);
});

const settle = (overrides: Partial<SettleState> = {}): SettleState => ({
    connected: true,
    loaded: true,
    modeKnown: true,
    redirecting: false,
    timedOut: false,
    ...overrides,
});

test('the loading screen stays until the config and the hardware mode are known', () => {
    assert.equal(isSettling(settle({ loaded: false })), true);
    assert.equal(isSettling(settle({ modeKnown: false })), true);
    assert.equal(isSettling(settle()), false);
});

test('the loading screen covers the jump to the configuration page', () => {
    assert.equal(isSettling(settle({ redirecting: true })), true);
});

test('the loading screen never hangs: disconnected or timed out releases it', () => {
    assert.equal(isSettling(settle({ connected: false, loaded: false })), false);
    assert.equal(isSettling(settle({ loaded: false, timedOut: true })), false);
});

test('robots without bus boards keep their own boot routing', () => {
    assert.equal(needsFirstSetup(state({ doc: arm })), false);
    assert.equal(needsFirstSetup(state({ doc: null })), false);
    assert.equal(hasGuidedBoards(busBoards), true);
});

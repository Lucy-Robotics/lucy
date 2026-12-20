import { test } from 'node:test';
import assert from 'node:assert/strict';
import { servoRadToJointRad } from '../src/Utils/actuatorJointMapping.ts';
import { handlerValueFor } from '../src/features/hardwareConfiguration/boards/servoJogMath.ts';

const ROW = { offsetRad: Math.PI / 2, direction: 1, scale: 1 };
const IDENTITY = { offsetRad: 0, direction: 1, scale: 1 };

test('with the identity mapping of production mode the joint angle still follows the row mapping', () => {
    const sent = handlerValueFor(100, ROW, IDENTITY);
    const expectedJointRad = (100 * Math.PI) / 180 - Math.PI / 2;
    assert.ok(Math.abs(servoRadToJointRad(sent, IDENTITY) - expectedJointRad) < 1e-9);
});

test('with the row mapping itself the servo angle is sent unchanged', () => {
    assert.ok(Math.abs(handlerValueFor(100, ROW, ROW) - (100 * Math.PI) / 180) < 1e-9);
});

test('the offset angle of the row gives a zero joint angle in either mode', () => {
    assert.ok(Math.abs(servoRadToJointRad(handlerValueFor(90, ROW, IDENTITY), IDENTITY)) < 1e-9);
    assert.ok(Math.abs(servoRadToJointRad(handlerValueFor(90, ROW, ROW), ROW)) < 1e-9);
});

test('a reversed row flips the joint angle', () => {
    const reversed = { ...ROW, direction: -1 };
    assert.ok(handlerValueFor(100, reversed, IDENTITY) < 0);
});

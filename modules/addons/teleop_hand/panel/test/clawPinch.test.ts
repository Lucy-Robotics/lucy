import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clawOpenness, OPEN_AT, PINCHED_AT, pinchSpread } from '../clawPinch.ts';
import type { Point3D } from '../geometry.ts';

function handWithSpread(spread: number, scale = 1): Point3D[] {
    const hand: Point3D[] = Array.from({ length: 21 }, () => ({ x: 0, y: 0, z: 0 }));
    hand[9] = { x: 0, y: -100 * scale, z: 0 };
    for (const tip of [8, 12, 16, 20]) hand[tip] = { x: 0, y: -200 * scale, z: 0 };
    hand[4] = { x: spread * 100 * scale, y: -200 * scale, z: 0 };
    return hand;
}

test('the spread is the thumb to fingertips distance over the wrist to middle knuckle length', () => {
    assert.ok(Math.abs(pinchSpread(handWithSpread(1.2)) - 1.2) < 1e-9);
});

test('a pinch measured at 0.24 closes the claw fully', () => {
    assert.equal(clawOpenness(handWithSpread(0.24)), 0);
});

test('a rotated pinch measured at 0.61 leaves the claw under 15 percent open', () => {
    assert.ok(clawOpenness(handWithSpread(0.61)) < 0.15);
});

test('a spread hand measured at 1.71 opens the claw fully', () => {
    assert.equal(clawOpenness(handWithSpread(1.71)), 1);
});

test('openness is linear between the pinched and open thresholds', () => {
    assert.ok(Math.abs(clawOpenness(handWithSpread((PINCHED_AT + OPEN_AT) / 2)) - 0.5) < 1e-9);
});

test('the distance to the camera does not change the claw', () => {
    assert.equal(clawOpenness(handWithSpread(1, 0.5)), clawOpenness(handWithSpread(1, 3)));
});

test('a degenerate hand with no size closes the claw instead of returning NaN', () => {
    const hand = Array.from({ length: 21 }, () => ({ x: 0, y: 0, z: 0 }));
    assert.equal(clawOpenness(hand), 0);
});

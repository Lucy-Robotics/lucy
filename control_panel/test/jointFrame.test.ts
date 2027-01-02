/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { decodeJointFrame, encodeJointFrame } from '../src/Services/api/jointFrame.ts';

const frame = { seq: 7, tUs: 123_456_789, durationMs: 50, joints: [0.5, -1.5, 3] };

test('a six joint frame is forty bytes, as lucy-api expects', () => {
    assert.equal(encodeJointFrame({ ...frame, joints: [0, 0, 0, 0, 0, 0] }).byteLength, 40);
});

test('decode returns the encoded frame', () => {
    assert.deepEqual(decodeJointFrame(encodeJointFrame(frame)), frame);
});

test('decode rejects a body shorter than its joint count', () => {
    assert.equal(decodeJointFrame(encodeJointFrame(frame).slice(0, 20)), null);
});

test('a duration above the u16 range is capped instead of wrapping', () => {
    assert.equal(decodeJointFrame(encodeJointFrame({ ...frame, durationMs: 100_000 }))?.durationMs, 0xffff);
});

import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { LINK_TOLERANCE_M, linkDivergence } from '../src/Utils/linkDivergence.ts';

const TOLERANCE_RAD = 0.035;
const pose = (x: number, angle = 0) =>
    new THREE.Matrix4().compose(
        new THREE.Vector3(x, 0.2, 0.5),
        new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), angle),
        new THREE.Vector3(1, 1, 1),
    );

test('a link the robot already covers is within one tolerance', () => {
    assert.ok(linkDivergence(pose(0.1), pose(0.1 + LINK_TOLERANCE_M / 2, 0.01), TOLERANCE_RAD) < 1);
});

test('the larger of the distance and the angle decides how far a link is', () => {
    const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-6, `${actual} is not ${expected}`);
    near(linkDivergence(pose(0.1), pose(0.1 + 4 * LINK_TOLERANCE_M, TOLERANCE_RAD), TOLERANCE_RAD), 4);
    near(linkDivergence(pose(0.1), pose(0.1 + LINK_TOLERANCE_M, 6 * TOLERANCE_RAD), TOLERANCE_RAD), 6);
});

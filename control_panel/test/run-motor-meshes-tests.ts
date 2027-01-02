/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import * as THREE from 'three';
import { motorMeshesOf, overheatedMeshesOf } from '../src/Utils/motorMeshes.ts';

function visual(file: string): { group: THREE.Group; mesh: THREE.Mesh } {
    const group = new THREE.Group();
    const mesh = new THREE.Mesh();
    group.add(mesh);
    Object.assign(group, {
        isURDFVisual: true,
        urdfNode: { querySelector: () => ({ getAttribute: () => file }) },
    });
    return { group, mesh };
}

function theMotorInTheParentLinkIsTheJointsMotor() {
    const parentLink = new THREE.Group();
    const joint = new THREE.Group();
    const childLink = new THREE.Group();
    const parentMotor = visual('stl/sts3215_03a_v1.stl');
    const parentPlastic = visual('stl/upper_arm_so101_v1.stl');
    const childMotor = visual('stl/sts3215_03a_no_horn_v1.stl');
    parentLink.add(parentMotor.group, parentPlastic.group, joint);
    joint.add(childLink);
    childLink.add(childMotor.group);

    assert.deepEqual([...motorMeshesOf(joint)], [parentMotor.mesh]);
}

function aJointWithoutAMotorMeshHasNoMotor() {
    const parentLink = new THREE.Group();
    const joint = new THREE.Group();
    parentLink.add(visual('stl/moving_jaw_so101_v1.stl').group, joint);
    assert.equal(motorMeshesOf(joint).size, 0);
}

function anOverheatedJointShowsItsMotorOrElseThePartItMoves() {
    const parentLink = new THREE.Group();
    const motor = visual('stl/sts3215_03a_v1.stl');
    const joint = new THREE.Group();
    const childLink = Object.assign(new THREE.Group(), { isURDFLink: true });
    const hand = visual('stl/hand.stl');
    const nextJoint = new THREE.Group();
    nextJoint.add(visual('stl/finger.stl').group);
    parentLink.add(joint);
    joint.add(childLink);
    childLink.add(hand.group, nextJoint);
    assert.deepEqual([...overheatedMeshesOf(joint)], [hand.mesh]);

    parentLink.add(motor.group);
    assert.deepEqual([...overheatedMeshesOf(joint)], [motor.mesh]);
}

const checks = [theMotorInTheParentLinkIsTheJointsMotor, aJointWithoutAMotorMeshHasNoMotor, anOverheatedJointShowsItsMotorOrElseThePartItMoves];

for (const check of checks) check();
console.log(`motor meshes: ${checks.length} checks passed`);

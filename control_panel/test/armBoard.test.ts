/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import { armColor, copyablePort, isRealArmSerial } from '../src/Utils/armIdentity.ts';
import { BOARD_MATERIAL, isBoardMesh, paintBoard } from '../src/Utils/paintBoard.ts';

function arm(): { robot: URDFRobot; board: THREE.Mesh; body: THREE.Mesh } {
    const robot = new THREE.Group() as unknown as URDFRobot;
    const board = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshPhongMaterial({ name: BOARD_MATERIAL, color: 0x595959 }));
    const body = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshPhongMaterial({ name: '3d_printed', color: 0xffd11f }));
    robot.add(board, body);
    return { robot, board, body };
}

const colorOf = (mesh: THREE.Mesh) => (mesh.material as THREE.MeshPhongMaterial).color.getHexString();

test('an arm keeps its colour on every port and Lucy run, and the simulated arm has none', () => {
    assert.equal(armColor('5A7A016372'), armColor('5A7A016372'));
    assert.equal(armColor('SIMULATED'), null);
    assert.equal(armColor(''), null);
    const colors = new Set(['5A7A016372', '5A7A016373', '58FA083324', '58FA083325', 'B4E62D3C9A01'].map(armColor));
    assert.ok(colors.size >= 3, `${[...colors]}`);
});

test('only the board plate is the board under the pointer, painted or not', () => {
    const { robot, board, body } = arm();
    assert.equal(isBoardMesh(robot, board), true);
    assert.equal(isBoardMesh(robot, body), false);
    assert.equal(isBoardMesh(robot, undefined), false);
    paintBoard(robot, '#e5484d');
    assert.equal(isBoardMesh(robot, board), true);
});

test('only a plugged arm with a USB serial counts as a real arm, not the mock backend', () => {
    assert.equal(isRealArmSerial('5A7A016372'), true);
    assert.equal(isRealArmSerial('SIMULATED'), false);
    assert.equal(isRealArmSerial(''), false);
});

test('only the board takes the arm colour, and an unknown arm gets the URDF colour back', () => {
    const { robot, board, body } = arm();
    paintBoard(robot, '#e5484d');
    assert.equal(colorOf(board), 'e5484d');
    assert.equal(colorOf(body), 'ffd11f');
    paintBoard(robot, null);
    assert.equal(colorOf(board), '595959');
});

test('a copy of the robot paints its own board, so the leader and the follower differ', () => {
    const { robot, board } = arm();
    paintBoard(robot, '#e5484d');
    const copy = robot.clone() as URDFRobot;
    const copyBoard = copy.children[0] as THREE.Mesh;
    paintBoard(copy, '#30a46c');
    assert.equal(colorOf(board), 'e5484d');
    assert.equal(colorOf(copyBoard), '30a46c');
    paintBoard(copy, null);
    assert.equal(colorOf(copyBoard), '595959');
});

test('only a real arm with a known port offers its port to copy', () => {
    assert.equal(copyablePort({ serial: '5A7A016372', port: '/dev/cu.usbmodem1' }), '/dev/cu.usbmodem1');
    assert.equal(copyablePort({ serial: 'SIMULATED', port: '/dev/null' }), undefined);
    assert.equal(copyablePort({ serial: '5A7A016372', port: '' }), undefined);
    assert.equal(copyablePort(null), undefined);
});

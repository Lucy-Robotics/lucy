/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { createInvalidateSpy, scene as sceneOf } from './invalidateSpy.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { URDFJoint, URDFLink, URDFRobot, URDFVisual } from 'urdf-loader/src/URDFClasses.js';
import { FULL_OPACITY_DIVERGENCE, fadeLinksByDistance } from '../src/Utils/ghostLinks.ts';
import { RobotGhost } from '../src/Components/RobotGhost.tsx';
import { JointMoveContext, createJointMoveStore } from '../src/hooks/useJointMove.ts';
import { useGhostRobot } from '../src/hooks/useGhostRobot.ts';
import { TARGET_REACHED_TOLERANCE_RAD } from '../src/Utils/robotModel.utils.ts';
import { jointStateMessageOf, jointPositionsOf } from '../src/Utils/jointStateMessage.ts';

function part() {
    const node = new URDFVisual();
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.1, 0.1), new THREE.MeshStandardMaterial({ color: 0xffffff }));
    node.add(mesh);
    return { node, mesh };
}

function joint(name: string) {
    const j = new URDFJoint();
    Object.assign(j, { name, urdfName: name, jointType: 'revolute', axis: new THREE.Vector3(0, 0, 1) });
    j.limit.lower = -Math.PI;
    j.limit.upper = Math.PI;
    j.position.set(0, 0, 0.2);
    return j;
}

function link(name: string) {
    return Object.assign(new URDFLink(), { name, urdfName: name });
}

function arm() {
    const robot = Object.assign(new URDFRobot(), { name: 'base', urdfName: 'base' });
    const shoulder = joint('Shoulder');
    const upperArm = link('upper_arm');
    const elbow = joint('Elbow');
    const forearm = link('forearm');
    const gauge = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial());
    const parts = { base: part(), upperArm: part(), forearm: part() };
    robot.add(parts.base.node, shoulder);
    shoulder.add(upperArm);
    upperArm.add(parts.upperArm.node, elbow, gauge);
    elbow.add(forearm);
    forearm.add(parts.forearm.node);
    const joints = { Shoulder: shoulder, Elbow: elbow };
    const links = { base: robot as URDFLink, upper_arm: upperArm, forearm };
    Object.assign(robot, { joints, links, colliders: {}, visual: {}, frames: { ...joints, ...links } });
    robot.updateMatrixWorld(true);
    return { robot, parts, gauge };
}

const visualOf = (robot: URDFRobot, linkName: string) => robot.links[linkName].children.find((c) => (c as URDFVisual).isURDFVisual)!;
const opacityOf = (robot: URDFRobot, linkName: string) => ((visualOf(robot, linkName).children[0] as THREE.Mesh).material as THREE.Material).opacity;

test('only the ghost links away from the real robot are drawn', () => {
    const { robot } = arm();
    const ghost = arm().robot;
    ghost.joints.Elbow.setJointValue(1);
    fadeLinksByDistance(ghost, robot, 0.15);
    assert.equal(visualOf(ghost, 'base').visible, false, 'a link where the robot already is stays hidden');
    assert.equal(visualOf(ghost, 'upper_arm').visible, false);
    assert.equal(visualOf(ghost, 'forearm').visible, true, 'the link moved by the target is ghosted');
});

test('a ghost link the robot does not have is always drawn', () => {
    const { robot } = arm();
    const ghost = arm().robot;
    delete (robot.links as Record<string, URDFLink>).forearm;
    fadeLinksByDistance(ghost, robot, 0.15);
    assert.equal(visualOf(ghost, 'forearm').visible, true);
});

test('a ghost link fades steadily as the robot closes in and is gone at the tolerance', () => {
    const { robot } = arm();
    const ghost = arm().robot;
    ghost.joints.Elbow.setJointValue(1);
    const opacityAt = (tolerancesLeft: number) => {
        robot.joints.Elbow.setJointValue(1 - tolerancesLeft * TARGET_REACHED_TOLERANCE_RAD);
        robot.updateMatrixWorld(true);
        fadeLinksByDistance(ghost, robot, 0.15);
        return opacityOf(ghost, 'forearm');
    };
    assert.equal(opacityAt(FULL_OPACITY_DIVERGENCE + 2), 0.15, 'far away it has the full ghost opacity');
    let previous = opacityAt(FULL_OPACITY_DIVERGENCE);
    assert.ok(Math.abs(previous - 0.15) < 1e-6);
    for (let left = FULL_OPACITY_DIVERGENCE - 0.5; left > 1; left -= 0.5) {
        const opacity = opacityAt(left);
        assert.ok(opacity < previous, `it keeps fading at ${left} tolerances`);
        assert.ok(previous - opacity < 0.15 / 10, `no visible step at ${left} tolerances`);
        previous = opacity;
    }
    assert.ok(opacityAt(1) < 1e-6);
    assert.equal(opacityAt(0.99), 0);
    assert.equal(visualOf(ghost, 'forearm').visible, false);
});

test('a ghost whose target ends fades out, hides, and stops asking for frames', async () => {
    const { robot } = arm();
    const ghost = arm().robot;
    const { spy, probe } = createInvalidateSpy();
    const view = (pose: { Elbow: number } | null) => sceneOf(probe, React.createElement(RobotGhost, { ghost, robot, pose, opacity: 0.15 }));
    const partlyThere = { Elbow: 5 * TARGET_REACHED_TOLERANCE_RAD };
    const scene = await renderScene(view(partlyThere));
    await scene.advanceFrames(30, 0.016);
    const start = opacityOf(ghost, 'forearm');
    assert.ok(start > 0 && start < 0.15, 'the link is on the distance slope');
    const settledCalls = spy.calls;
    await scene.advanceFrames(10, 0.016);
    assert.equal(spy.calls, settledCalls, 'a steady ghost asks for no frame');

    await scene.update(view(null));
    await scene.advanceFrames(1, 5);
    let previous = opacityOf(ghost, 'forearm');
    assert.ok(previous > start / 2 && previous < start, 'the first frame after an idle canvas does not end the fade');
    assert.equal(ghost.joints.Elbow.angle, partlyThere.Elbow, 'the ghost keeps its last pose');
    for (let i = 0; i < 6; i++) {
        const calls = spy.calls;
        await scene.advanceFrames(1, 0.016);
        const opacity = opacityOf(ghost, 'forearm');
        assert.ok(opacity < previous && opacity > 0);
        assert.ok(spy.calls > calls, 'the fade asks for its next frame');
        previous = opacity;
    }

    await scene.update(view(partlyThere));
    await scene.advanceFrames(1, 0.016);
    const back = opacityOf(ghost, 'forearm');
    assert.ok(back > previous && back < start, 'a new target brings it back without a jump');
    await scene.advanceFrames(30, 0.016);
    assert.equal(opacityOf(ghost, 'forearm'), start);

    await scene.update(view(null));
    await scene.advanceFrames(30, 0.016);
    assert.equal(opacityOf(ghost, 'forearm'), 0);
    assert.equal(ghost.parent!.visible, false);
    const hiddenCalls = spy.calls;
    await scene.advanceFrames(10, 0.016);
    assert.equal(spy.calls, hiddenCalls, 'a hidden ghost asks for no frame');
    await scene.unmount();
});

test('the ghost follows the real robot and takes the target only on the targeted joints', async () => {
    const { robot } = arm();
    const ghost = arm().robot;
    robot.joints.Shoulder.setJointValue(0.4);
    const h = React.createElement;
    const scene = await renderScene(h(RobotGhost, { ghost, robot, pose: { Elbow: 1.2 }, opacity: 0.15 }));
    await scene.advanceFrames(1, 0.016);
    assert.equal(ghost.joints.Shoulder.angle, 0.4, 'an untargeted joint sits where the robot is');
    assert.equal(ghost.joints.Elbow.angle, 1.2, 'a targeted joint sits at the target');
    assert.equal(visualOf(ghost, 'forearm').visible, true);
    assert.equal(ghost.parent!.visible, true);
    await scene.advanceFrames(30, 0.016);
    await scene.update(h(RobotGhost, { ghost, robot, pose: { Elbow: 1.2 }, opacity: 0.5 }));
    await scene.advanceFrames(1, 0.016);
    assert.equal(opacityOf(ghost, 'forearm'), 0.5, 'the opacity slider applies live');

    await scene.update(h(RobotGhost, { ghost, robot, pose: null, opacity: 0.15 }));
    await scene.advanceFrames(30, 0.016);
    robot.joints.Shoulder.setJointValue(-0.4);
    await scene.advanceFrames(1, 0.016);
    assert.equal(ghost.parent!.visible, false, 'with no target there is no ghost');
    assert.equal(ghost.joints.Shoulder.angle, 0.4, 'a hidden ghost is not updated');
    await scene.unmount();
});

test('the ghost of a dragged part follows the pointer and is clearly seen from the first degrees', async () => {
    const { robot } = arm();
    const ghost = arm().robot;
    const store = createJointMoveStore();
    const view = (isDragged: boolean, opacity: number) => React.createElement(JointMoveContext.Provider, { value: store },
        React.createElement(RobotGhost, { ghost, robot, pose: { Shoulder: 0.5 }, opacity, isDragged }));
    await act(async () => store.move('Elbow', TARGET_REACHED_TOLERANCE_RAD));
    const scene = await renderScene(view(true, 0.05));
    await scene.advanceFrames(30, 0.016);
    assert.equal(ghost.joints.Elbow.angle, TARGET_REACHED_TOLERANCE_RAD);
    assert.equal(ghost.joints.Shoulder.angle, 0.5, 'the other targets stay shown');
    assert.equal(opacityOf(ghost, 'forearm'), 0.4);
    await act(async () => store.move('Elbow', 1));
    await scene.advanceFrames(1, 0.016);
    assert.equal(ghost.joints.Elbow.angle, 1);
    await scene.update(view(true, 0.7));
    await scene.advanceFrames(1, 0.016);
    assert.equal(opacityOf(ghost, 'forearm'), 0.7, 'a stronger ghost stays as it is set');
    await scene.update(view(false, 0.05));
    await scene.advanceFrames(1, 0.016);
    assert.equal(opacityOf(ghost, 'forearm'), 0.05, 'after the release, the setting decides');
    await scene.unmount();
});

test('the ghost is a see-through copy that leaves the robot untouched', async () => {
    const { robot, parts } = arm();
    const hook = await renderHook(({ color }) => useGhostRobot(robot, color), { color: '#f7f1e5' });
    const ghost = hook.result.current!;
    const meshes: THREE.Mesh[] = [];
    ghost.traverse((o) => { if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh); });

    assert.notEqual(ghost, robot);
    assert.equal(meshes.length, 3, 'overlays hung on links, like effort gauges, are not copied');
    const materials = meshes.map((m) => m.material as THREE.MeshStandardMaterial);
    assert.equal(new Set(materials).size, 3, 'each link fades on its own material');
    assert.ok(materials.every((m) => m.transparent && !m.depthWrite && m.color.getHexString() === 'f7f1e5'));
    assert.ok(meshes.every((m) => m.renderOrder === 10 && !m.castShadow));
    const hitsOn = (name: string) => {
        ghost.updateMatrixWorld(true);
        return new THREE.Raycaster(new THREE.Vector3(0, 0, 5), new THREE.Vector3(0, 0, -1)).intersectObject(visualOf(ghost, name)).length;
    };
    assert.ok(hitsOn('forearm') > 0, 'a ghost part on screen can be grabbed');
    visualOf(ghost, 'forearm').visible = false;
    assert.equal(hitsOn('forearm'), 0, 'the pointer goes through a hidden ghost part to the robot');
    assert.ok(!materials.includes(parts.base.mesh.material), 'the real robot keeps its own material');

    await hook.rerender({ color: '#00ff41' });
    assert.ok(materials.every((m) => m.color.getHexString() === '00ff41'), 'a new theme colour recolours the ghost');
    let disposed = 0;
    materials.forEach((m) => m.addEventListener('dispose', () => { disposed++; }));
    await hook.unmount();
    assert.equal(disposed, 3, 'no ghost material is left behind');
});

test('no robot loaded means no ghost', async () => {
    const hook = await renderHook(() => useGhostRobot(null, '#ffffff'), {});
    assert.equal(hook.result.current, null);
    await hook.unmount();
});

test('a target pose survives the round trip through a joint state message', () => {
    assert.deepEqual(jointPositionsOf(jointStateMessageOf({ Elbow: 1.2, Shoulder: -0.3 })), { Elbow: 1.2, Shoulder: -0.3 });
    assert.deepEqual(jointStateMessageOf(null), { name: [], position: [] }, 'no target is sent as an empty message');
});

await act(async () => {});

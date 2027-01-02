/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { createInvalidateSpy, scene } from './invalidateSpy.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { useThree } from '@react-three/fiber';
import { URDFJoint, URDFLink, URDFRobot, URDFVisual } from 'urdf-loader/src/URDFClasses.js';
import { JointDrag, type JointDragProps } from '../src/Components/JointDrag.tsx';
import { JointRotationGizmo } from '../src/Components/JointRotationGizmo.tsx';
import { useGizmoJoint } from '../src/hooks/useGizmoJoint.ts';
import type { JointControlState } from '../src/Constants/robotTypes.ts';
import { JointMoveContext, createJointMoveStore } from '../src/hooks/useJointMove.ts';
import { jointTurnOf } from '../src/Utils/jointTurn.ts';

globalThis.AbortController = window.AbortController;

const SIZE = { left: 0, top: 0, width: 200, height: 200 };
const CAMERA_DISTANCE = 5;
const METERS_PER_PX = (2 * CAMERA_DISTANCE * Math.tan(THREE.MathUtils.degToRad(25))) / SIZE.height;
const px = (x: number, y: number) => ({ clientX: 100 + x / METERS_PER_PX, clientY: 100 - y / METERS_PER_PX });
const close = (actual: number | undefined, expected: number, message: string) => assert.ok(Math.abs(actual! - expected) < 1e-6, `${message}: ${actual}, not ${expected}`);

function arm(axis = new THREE.Vector3(0, 0, 1)) {
    const robot = Object.assign(new URDFRobot(), { name: 'base', urdfName: 'base' });
    const part = (parent: THREE.Object3D) => {
        const visual = new URDFVisual();
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.2, 0.2), new THREE.MeshStandardMaterial());
        visual.add(mesh);
        parent.add(visual);
        return mesh;
    };
    const joint = Object.assign(new URDFJoint(), { name: 'Pitch', urdfName: 'Pitch', jointType: 'revolute', axis });
    joint.limit.lower = -Math.PI;
    joint.limit.upper = Math.PI;
    const upperArm = Object.assign(new URDFLink(), { name: 'upper_arm', urdfName: 'upper_arm' });
    const hand = Object.assign(new URDFLink(), { name: 'hand', urdfName: 'hand' });
    const weld = Object.assign(new URDFJoint(), { name: 'weld', urdfName: 'weld', jointType: 'fixed' });
    const basePlate = part(robot);
    const armMesh = part(upperArm);
    const handMesh = part(hand);
    armMesh.position.set(1, 0, 0);
    robot.add(joint.add(upperArm.add(weld.add(hand))));
    Object.assign(robot, { joints: { Pitch: joint, weld }, links: { base: robot, upper_arm: upperArm, hand } });
    robot.updateMatrixWorld(true);
    return { robot, joint, basePlate, armMesh, handMesh };
}

const pitch = (limits: Partial<JointControlState> = {}): JointControlState => ({
    name: 'Pitch', displayName: 'Pitch', currentValue: 0, targetValue: 0, minValue: -Math.PI, maxValue: Math.PI, type: 'revolute', category: '', ...limits,
} as JointControlState);

const colors = { accent: '#00ff00', active: '#ffffff', ghost: '#ffffff', warning: '#ffaa00', text: '#ffffff', surface: '#111111', border: '#333333' };

async function openDrag(t: TestContext, props: Partial<JointDragProps> = {}, isGizmo = false, axis?: THREE.Vector3) {
    const model = arm(axis);
    const store = createJointMoveStore();
    const sent: [string, number][] = [];
    const dragging: boolean[] = [];
    const { spy, probe } = createInvalidateSpy();
    const controls = Object.assign(new THREE.EventDispatcher(), { enableRotate: true });
    let canvas!: HTMLCanvasElement;
    const Camera: React.FC = () => {
        const { camera, gl, set } = useThree();
        React.useMemo(() => {
            set({ controls: controls as never });
            Object.assign(camera, { fov: 50, aspect: 1, near: 0.1, far: 100 });
            camera.position.set(0, 0, CAMERA_DISTANCE);
            camera.lookAt(0, 0, 0);
            (camera as THREE.PerspectiveCamera).updateProjectionMatrix();
            camera.updateMatrixWorld();
            canvas = gl.domElement;
            Object.assign(canvas, { getBoundingClientRect: () => SIZE, setPointerCapture: () => {}, style: { cursor: 'auto' } });
        }, [camera, gl, set]);
        return null;
    };
    const element = (next: Partial<JointDragProps>) => {
        const options = {
            isControlOn: true, joints: [pitch()],
            onJointValueChange: (name: string, value: number) => sent.push([name, value]),
            onDraggingChange: (isDragging: boolean) => dragging.push(isDragging), ...next,
        };
        return scene(probe, React.createElement(Camera), React.createElement(
            JointMoveContext.Provider, { value: store }, isGizmo
                ? React.createElement(JointRotationGizmo, { ...options, joint: model.joint, colors })
                : React.createElement(JointDrag, { robot: model.robot, ghost: null, ...options }, React.createElement('primitive', { object: model.robot })),
        ));
    };
    const view = await renderScene(element(props));
    t.after(() => view.unmount());
    await view.advanceFrames(1, 0.016);
    const group = isGizmo ? view.scene.find(({ instance }) => instance.userData.isGizmoHit) : view.scene.children[0];
    const press = (object: THREE.Object3D, x: number, y: number, event: object = {}) => view.fireEvent(group, 'onPointerDown', {
        object, intersections: [{ object }], point: new THREE.Vector3(x, y, 0), pointerId: 1, isPrimary: true, button: 0, ...px(x, y),
        ray: new THREE.Ray(new THREE.Vector3(0, 0, CAMERA_DISTANCE), new THREE.Vector3(x, y, -CAMERA_DISTANCE).normalize()), ...event,
    });
    const fire = (type: string, event: object = {}) => act(async () => {
        window.dispatchEvent(Object.assign(new window.Event(type), { pointerId: 1, isPrimary: true, ...event }));
    });
    return {
        ...model, canvas, store, sent, dragging, controls, spy, view, press, fire,
        update: (next: Partial<JointDragProps>) => view.update(element(next)),
        moveTo: (x: number, y: number) => fire('pointermove', px(x, y)),
    };
}

test('dragging a part turns its joint under the pointer and sends the command once, on release', async (t) => {
    const drag = await openDrag(t);
    await drag.press(drag.armMesh, 1, 0);
    assert.equal(drag.controls.enableRotate, false, 'the camera stays still');
    await drag.moveTo(Math.SQRT1_2, Math.SQRT1_2);
    close(drag.store.get()?.value, Math.PI / 4, 'an eighth of a turn');
    await drag.moveTo(-1, 1);
    close(drag.store.get()?.value, 3 * Math.PI / 4, 'past the quarter turn');
    assert.deepEqual(drag.sent, [], 'nothing is sent during the drag');
    await drag.fire('pointerup');
    assert.deepEqual(drag.sent.map(([name]) => name), ['Pitch']);
    close(drag.sent[0][1], 3 * Math.PI / 4, 'the value sent');
    assert.equal(drag.store.get(), null);
    assert.equal(drag.controls.enableRotate, true, 'the camera turns again');
    await drag.moveTo(1, 1);
    assert.equal(drag.store.get(), null, 'a move after the release does nothing');
});

test('the ring turns its joint like a grabbed part: only on release, never without control', async (t) => {
    const drag = await openDrag(t, { joints: [pitch({ maxValue: 2 })] }, true);
    await drag.press(drag.armMesh, 1, 0);
    await drag.moveTo(Math.SQRT1_2, Math.SQRT1_2);
    close(drag.store.get()?.value, Math.PI / 4, 'an eighth of a turn');
    assert.equal(drag.controls.enableRotate, false, 'the camera stays still');
    await drag.moveTo(-1, 0.1);
    assert.equal(drag.store.get()?.value, 2, 'it stops at the limit');
    assert.deepEqual(drag.sent, [], 'nothing is sent during the drag');
    assert.deepEqual(drag.dragging, [true], 'the view is told, to show the ghost');
    await drag.fire('pointerup');
    assert.deepEqual(drag.sent, [['Pitch', 2]]);
    assert.deepEqual(drag.dragging, [true, false]);

    await drag.press(drag.armMesh, 1, 0);
    await drag.moveTo(0, 1);
    await drag.update({ isControlOn: false });
    await drag.fire('pointerup');
    assert.equal(drag.store.get(), null, 'the loss of the control cancels the drag');
    assert.equal(drag.sent.length, 1, 'and sends nothing');
});

test('the ring seen at an angle does not jump when it is grabbed by its thick edge', async (t) => {
    const drag = await openDrag(t, {}, true, new THREE.Vector3(1, 0, 1).normalize());
    const edge = new THREE.Vector3(0, 1, 0.3);
    const underPointer = CAMERA_DISTANCE / (CAMERA_DISTANCE - edge.z);
    await drag.press(drag.armMesh, 0, underPointer, { point: edge });
    await drag.moveTo(0.3, underPointer);
    assert.ok(Math.abs(drag.store.get()!.value) > 0.1, 'the joint follows the pointer');
    await drag.moveTo(0, underPointer);
    close(drag.store.get()?.value, 0, 'the pointer is back where it pressed');
});

test('the hand stays closed when a drag leaves the ring, and opens into an arrow without a drag', async (t) => {
    const drag = await openDrag(t, {}, true);
    const ring = drag.view.scene.find(({ instance }) => instance.userData.isGizmoHit);
    // React Three Fiber leaves the ring with the event that entered it: no button was down.
    const entered = { buttons: 0, point: new THREE.Vector3(1, 0, 0) };
    const cursor = () => drag.canvas.style.cursor;
    await drag.view.fireEvent(ring, 'onPointerMove', entered);
    assert.equal(cursor(), 'grab');
    await drag.view.fireEvent(ring, 'onPointerOut', entered);
    assert.equal(cursor(), 'auto');

    await drag.view.fireEvent(ring, 'onPointerMove', entered);
    await drag.press(drag.armMesh, 1, 0);
    await drag.view.fireEvent(ring, 'onPointerOut', entered);
    assert.equal(cursor(), 'grabbing', 'before the drag passes the threshold');
    await drag.moveTo(0, 1);
    await drag.view.fireEvent(ring, 'onPointerOut', entered);
    assert.equal(cursor(), 'grabbing', 'during the drag');
    await drag.fire('pointerup');
    assert.equal(cursor(), 'auto');
});

test('a click on a part shows its ring, a second one or the loss of the control hides it', async () => {
    const { robot, joint } = arm();
    const hook = await renderHook(({ isOn }: { isOn: boolean }) => useGizmoJoint(robot, undefined, isOn), { isOn: true });
    const click = (name: string) => act(async () => hook.result.current.toggleGizmo(name));
    await click('upper_arm');
    assert.equal(hook.result.current.gizmoJoint, joint);
    await click('upper_arm');
    assert.equal(hook.result.current.gizmoJoint, null);
    await click('base');
    assert.equal(hook.result.current.gizmoJoint, null, 'a part that no joint moves has no ring');
    await click('upper_arm');
    await hook.rerender({ isOn: false });
    await click('upper_arm');
    await hook.rerender({ isOn: true });
    assert.equal(hook.result.current.gizmoJoint, null, 'it does not come back by itself');
    await hook.unmount();
});

test('a part fixed on a moving part turns the joint that carries it', async (t) => {
    const drag = await openDrag(t);
    await drag.press(drag.handMesh, 1, 0);
    await drag.moveTo(0, 1);
    assert.equal(drag.store.get()?.name, 'Pitch');
});

test('the joint stops at its limit and moves again only when the pointer comes back to it', async (t) => {
    const drag = await openDrag(t, { joints: [pitch({ maxValue: 0.5 })] });
    await drag.press(drag.armMesh, 1, 0);
    await drag.moveTo(0, 1);
    assert.equal(drag.store.get()?.value, 0.5);
    await drag.moveTo(Math.cos(0.8), Math.sin(0.8));
    assert.equal(drag.store.get()?.value, 0.5, 'the pointer is still past the limit');
    await drag.moveTo(Math.cos(0.3), Math.sin(0.3));
    close(drag.store.get()?.value, 0.3, 'back within the limits');
});

test('the drag starts from the angle of what is grabbed: the robot, or its ghost', async (t) => {
    const ghostArm = arm();
    const drag = await openDrag(t, { ghost: ghostArm.robot });
    drag.joint.setJointValue(0.2);
    ghostArm.joint.setJointValue(1);
    await drag.press(drag.armMesh, 1, 0);
    await drag.moveTo(Math.cos(0.1), Math.sin(0.1));
    close(drag.store.get()?.value, 0.3, 'from the robot');
    await drag.fire('pointerup');
    await drag.press(ghostArm.armMesh, 1, 0);
    await drag.moveTo(Math.cos(0.1), Math.sin(0.1));
    close(drag.store.get()?.value, 1.1, 'from the ghost');
});

test('a click moves nothing', async (t) => {
    const drag = await openDrag(t);
    await drag.press(drag.armMesh, 1, 0);
    const { clientX, clientY } = px(1, 0);
    await drag.fire('pointermove', { clientX: clientX + 3, clientY });
    await drag.fire('pointerup');
    assert.deepEqual(drag.sent, []);
    assert.equal(drag.controls.enableRotate, true);
});

test('the camera keeps the gestures that are not a drag of a movable part', async (t) => {
    const drag = await openDrag(t);
    const isLeftToCamera = async (...press: Parameters<typeof drag.press>) => {
        await drag.press(...press);
        assert.equal(drag.controls.enableRotate, true);
        await drag.moveTo(0, 1);
        assert.equal(drag.store.get(), null);
    };
    await isLeftToCamera(drag.basePlate, 0, 0);
    await isLeftToCamera(drag.armMesh, 1, 0, { intersections: [{ object: drag.basePlate }, { object: drag.armMesh }] });
    await isLeftToCamera(drag.armMesh, 1, 0, { button: 2 });
    await isLeftToCamera(drag.armMesh, 1, 0, { shiftKey: true });
    await isLeftToCamera(drag.armMesh, 1, 0, { isPrimary: false });
    drag.joint.jointType = 'prismatic';
    await isLeftToCamera(drag.armMesh, 1, 0);
    drag.joint.jointType = 'revolute';
    await drag.update({ isControlOn: false });
    await isLeftToCamera(drag.armMesh, 1, 0);
});

test('a second finger, the loss of the control or of the joint ends the drag without a command', async (t) => {
    const drag = await openDrag(t);
    const losses: [string, () => Promise<void>][] = [
        ['second finger', () => drag.fire('pointerdown', { pointerId: 2, isPrimary: false })],
        ['control', () => drag.update({ isControlOn: false })],
        ['joint', () => drag.update({ joints: [] })],
    ];
    for (const [name, lose] of losses) {
        await drag.update({});
        await drag.press(drag.armMesh, 1, 0);
        await drag.moveTo(0, 1);
        assert.ok(drag.store.get(), name);
        await lose();
        assert.equal(drag.store.get(), null, name);
        assert.equal(drag.controls.enableRotate, true, name);
        await drag.fire('pointerup');
        assert.deepEqual(drag.sent, [], name);
    }
});

test('a canceled pointer, another window or a hidden page ends the drag like a release', async (t) => {
    const drag = await openDrag(t);
    const hide = async () => {
        Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
        await act(async () => { document.dispatchEvent(new window.Event('visibilitychange')); });
        Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
    };
    for (const end of [() => drag.fire('pointercancel'), () => drag.fire('blur'), hide]) {
        await drag.press(drag.armMesh, 1, 0);
        await drag.moveTo(0, 1);
        await end();
        assert.equal(drag.sent.splice(0).length, 1);
        assert.equal(drag.store.get(), null);
        assert.equal(drag.controls.enableRotate, true);
    }
});

test('a held part asks for no frame while the pointer is still', async (t) => {
    const drag = await openDrag(t);
    await drag.press(drag.armMesh, 1, 0);
    await drag.moveTo(0, 1);
    await drag.view.advanceFrames(5, 0.016);
    const before = drag.spy.calls;
    await drag.view.advanceFrames(30, 0.016);
    assert.equal(drag.spy.calls, before);
});

test('a joint seen from the side turns steadily with the pointer, past the edge of the part', () => {
    const view = new THREE.Vector3(0, 0, -1);
    for (const tilt of [0, 0.05, -0.05]) {
        const { joint } = arm(new THREE.Vector3(1, 0, tilt).normalize());
        for (const depth of [0.1, -0.1]) {
            const turn = jointTurnOf(joint, new THREE.Vector3(0, 0, depth), view);
            let last = new THREE.Vector3(0, 0, depth);
            let angle = 0;
            for (let y = 0.01; y <= 0.3; y += 0.01) {
                const next = new THREE.Vector3(0, y, depth);
                const step = turn.angleBetween(last, next);
                assert.ok(Math.abs(step + Math.sign(depth) * 0.1) < 0.01, `tilt ${tilt}, depth ${depth}: step of ${step} rad`);
                angle += step;
                last = next;
            }
            assert.ok(Math.abs(angle) > 2.8);
        }
    }
});

test('a pointer that crosses the axis does not throw the joint around', () => {
    const { joint } = arm();
    const turn = jointTurnOf(joint, new THREE.Vector3(0.1, 0, 0), new THREE.Vector3(0, 0, -1));
    assert.ok(Math.abs(turn.angleBetween(new THREE.Vector3(0.001, 0, 0), new THREE.Vector3(-0.001, 0.0001, 0))) < 0.4);
});

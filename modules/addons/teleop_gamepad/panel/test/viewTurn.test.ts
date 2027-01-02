import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Euler, PerspectiveCamera, Vector3 } from 'three';
import { savedCamera, type Vec3 } from '@panel/Utils/camera.utils.ts';
import type { ActionInfo } from '../bindings.ts';
import { viewTurn } from '../viewTurn.ts';

const DRAWN = new Euler(-Math.PI / 2, 0, 0);
const TARGET: Vec3 = [0.1, 0.2, 0.3];
const ACTIONS: ActionInfo[] = [
    { action: 'side', input: 'axis', label: '', hint: '', along: 'x', mm_per_s: 225 },
    { action: 'forward', input: 'axis', label: '', hint: '', along: 'y', mm_per_s: -225 },
];
const LEFT = () => new Vector3(0.1, 0, 0);
const AWAY = () => new Vector3(0, -0.1, 0);

function look(from: Vec3) {
    savedCamera.target = TARGET;
    savedCamera.position = TARGET.map((value, i) => value + from[i]) as Vec3;
}

function onScreen(velocity: Vector3) {
    const camera = new PerspectiveCamera(50, 1, 0.01, 50);
    camera.position.set(...savedCamera.position);
    camera.lookAt(...savedCamera.target);
    camera.updateMatrixWorld();
    const end = new Vector3(...TARGET).add(velocity.clone().applyEuler(DRAWN));
    return { depth: camera.position.distanceTo(end) - camera.position.distanceTo(new Vector3(...TARGET)), ...end.project(camera) };
}

for (const [side, from] of Object.entries<Vec3>({
    front: [0, 1, 3], back: [0, 1, -3], left: [-3, 1, 0], right: [3, 1, 0], corner: [2, 0.5, -1], above: [0.001, 3, 0], 'top view': [3e-6, 3, 0], below: [1, -2, 1],
})) {
    test(`seen from the ${side}, left is left on the screen and forward goes away`, () => {
        look(from);
        const left = onScreen(viewTurn().apply(LEFT(), ACTIONS));
        assert.ok(left.x < -0.01 && Math.abs(left.y) < 0.01, JSON.stringify(left));
        const away = viewTurn().apply(AWAY(), ACTIONS);
        assert.ok(Math.abs(onScreen(away).x) < 1e-6 && onScreen(away).depth > 0, JSON.stringify(onScreen(away)));
        assert.ok(Math.abs(away.length() - 0.1) < 1e-9 && away.z === 0);
    });
}

test('turning the view during a move does not bend it, the next move follows it', () => {
    const view = viewTurn();
    look([0, 1, 3]);
    const first = view.apply(LEFT(), ACTIONS);
    look([3, 1, 0]);
    assert.deepEqual(view.apply(LEFT(), ACTIONS), first);
    view.apply(new Vector3(0, 0, 0.1), ACTIONS);
    assert.ok(onScreen(view.apply(LEFT(), ACTIONS)).x < -0.01);
});

test('up and down never change', () => {
    look([2, 1, -1]);
    assert.deepEqual(viewTurn().apply(new Vector3(0, 0, 0.1), ACTIONS), new Vector3(0, 0, 0.1));
});

test('without a direction in the view the last one stays, and the axes of the arm before any', () => {
    const view = viewTurn();
    for (const none of [[0, 3, 0], [0, 0, 0], [NaN, 1, 1]] as Vec3[]) {
        look(none);
        assert.deepEqual(view.apply(LEFT(), ACTIONS), LEFT());
        view.release();
    }
    look([0, 1, 3]);
    const seen = view.apply(LEFT(), ACTIONS);
    view.release();
    look([0, 3, 0]);
    assert.deepEqual(view.apply(LEFT(), ACTIONS), seen);
});

test('a robot file without a forward action keeps its own axes', () => {
    look([0, 1, 3]);
    assert.deepEqual(viewTurn().apply(LEFT(), ACTIONS.slice(0, 1)), LEFT());
});

import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import random from '../index.tsx';

const page = (isSending: boolean, moves: [number, string][]) => ({
    isSending,
    joints: [{ name: 'a' }, { name: 'b' }] as never,
    loadPose: () => {},
    publishPose: () => {},
    moveJointFraction: (fraction: number, name: string) => { moves.push([fraction, name]); },
});

test('RANDOM moves every joint to a point of its range', () => {
    const moves: [number, string][] = [];
    random.useWindow!(page(true, moves)).railItem.onClick();
    assert.deepEqual(moves.map(([, name]) => name), ['a', 'b']);
    assert.ok(moves.every(([fraction]) => fraction >= 0 && fraction <= 1));
});

test('RANDOM is disabled while Control Robot is OFF', () => {
    assert.equal(random.useWindow!(page(false, [])).railItem.disabled, true);
});

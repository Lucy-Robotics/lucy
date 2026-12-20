import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sameEdges, scrollEdges } from '../src/Components/scrollEdges.ts';

test('at the very top only the bottom shadow shows', () => {
    assert.deepEqual(scrollEdges(0, 400, 1000), { top: false, bottom: true });
});

test('in the middle both shadows show', () => {
    assert.deepEqual(scrollEdges(250, 400, 1000), { top: true, bottom: true });
});

test('at the very bottom only the top shadow shows', () => {
    assert.deepEqual(scrollEdges(600, 400, 1000), { top: true, bottom: false });
});

test('content that fits shows no shadow', () => {
    assert.deepEqual(scrollEdges(0, 400, 400), { top: false, bottom: false });
});

test('a sub-pixel gap at an edge does not light the shadow', () => {
    assert.deepEqual(scrollEdges(0.5, 400, 400.5), { top: false, bottom: false });
});

test('equal edges are recognised so the view does not re-render', () => {
    assert.equal(sameEdges({ top: true, bottom: false }, { top: true, bottom: false }), true);
    assert.equal(sameEdges({ top: true, bottom: false }, { top: true, bottom: true }), false);
});

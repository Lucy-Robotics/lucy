import { test } from 'node:test';
import assert from 'node:assert/strict';
import { hiddenEdges, sameEdges, viewTopOffset } from '../src/Components/scrollEdges.ts';

const view = { top: 60, bottom: 860 };

test('a card fully inside the view shows no shadow', () => {
    assert.deepEqual(hiddenEdges({ top: 100, bottom: 700 }, view), { top: false, bottom: false });
});

test('a card taller than the view below the fold shows only the bottom shadow', () => {
    assert.deepEqual(hiddenEdges({ top: 100, bottom: 1500 }, view), { top: false, bottom: true });
});

test('a card scrolled half out at the top shows only the top shadow', () => {
    assert.deepEqual(hiddenEdges({ top: -400, bottom: 700 }, view), { top: true, bottom: false });
});

test('a card crossing both ends of the view shows both shadows', () => {
    assert.deepEqual(hiddenEdges({ top: -400, bottom: 1500 }, view), { top: true, bottom: true });
});

test('the sticky header height counts as the top of the view', () => {
    assert.deepEqual(hiddenEdges({ top: 40, bottom: 700 }, view), { top: true, bottom: false });
});

test('a sub-pixel overhang does not light the shadow', () => {
    assert.deepEqual(hiddenEdges({ top: 59.5, bottom: 860.5 }, view), { top: false, bottom: false });
});

test('inside a scroll container the header is already above it, so no offset is added twice', () => {
    assert.equal(viewTopOffset(true, 48), 0);
});

test('when the window scrolls, the sticky header height is the top of the view', () => {
    assert.equal(viewTopOffset(false, 48), 48);
});

test('equal edges are recognised so the view does not re-render', () => {
    assert.equal(sameEdges({ top: true, bottom: false }, { top: true, bottom: false }), true);
    assert.equal(sameEdges({ top: true, bottom: false }, { top: true, bottom: true }), false);
});

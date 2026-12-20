import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useScrollIntoViewWhen } from '../src/features/hardwareConfiguration/boards/useScrollIntoViewWhen.ts';

const Probe: React.FC<{ active: boolean }> = ({ active }) => {
    const target = useScrollIntoViewWhen(active);
    return React.createElement('div', { ref: target, 'data-testid': 'target' });
};

const withScrollSpy = async (run: (calls: unknown[][]) => Promise<void>) => {
    const calls: unknown[][] = [];
    const original = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (...args: unknown[]) {
        calls.push(args);
    } as typeof Element.prototype.scrollIntoView;
    try {
        await run(calls);
    } finally {
        Element.prototype.scrollIntoView = original;
    }
};

test('the target scrolls into view smoothly when the work starts', async () => {
    await withScrollSpy(async (calls) => {
        const view = await render(React.createElement(Probe, { active: false }));
        assert.equal(calls.length, 0);
        await view.rerender(React.createElement(Probe, { active: true }));
        assert.deepEqual(calls, [[{ behavior: 'smooth', block: 'nearest' }]]);
        await view.unmount();
    });
});

test('it scrolls once per start, not on every render while the work runs', async () => {
    await withScrollSpy(async (calls) => {
        const view = await render(React.createElement(Probe, { active: true }));
        await view.rerender(React.createElement(Probe, { active: true }));
        assert.equal(calls.length, 1);
        await view.unmount();
    });
});

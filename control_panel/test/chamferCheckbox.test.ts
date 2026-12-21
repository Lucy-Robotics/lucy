import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ChamferCheckbox } from '../src/Components/ChamferCheckbox.tsx';

async function renderCheckbox(props: { checked: boolean; disabled?: boolean }) {
    const asked: boolean[] = [];
    const view = await render(React.createElement(ChamferCheckbox, {
        ...props, onChange: (checked: boolean) => asked.push(checked), children: 'Fast',
    }));
    return { ...view, asked, label: view.container.querySelector('label')! };
}

test('a click on the label asks for the opposite state', async () => {
    for (const checked of [false, true]) {
        const view = await renderCheckbox({ checked });
        await act(async () => view.label.click());
        assert.deepEqual(view.asked, [!checked]);
        await view.unmount();
    }
});

test('a disabled checkbox ignores clicks', async () => {
    const view = await renderCheckbox({ checked: false, disabled: true });
    await act(async () => view.label.click());
    assert.deepEqual(view.asked, []);
    await view.unmount();
});

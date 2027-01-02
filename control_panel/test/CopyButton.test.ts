/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { fakeClipboard } from './fakeClipboard.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { CopyButton } from '../src/Components/CopyButton.tsx';
import { AdvancedCssTab } from '../src/Components/ThemeModal/AdvancedCssTab.tsx';
import { LUCY_THEME_TEMPLATE_CSS } from '../src/Constants/themeTemplate.ts';

const element = React.createElement(CopyButton, { text: 'lucy list\nlucy up', what: 'commands' });
const click = (button: HTMLElement) => act(async () => button.click());

for (const [page, api] of [['https or localhost', true], ['http on the local network', false]] as const) {
    test(`on ${page}, a click copies the text, says "Copied", then offers "Copy" again`, async () => {
        const copied = fakeClipboard({ api });
        const view = await render(element);
        const button = view.container.querySelector('button')!;
        assert.equal(button.textContent, 'Copy');
        await click(button);
        assert.deepEqual(copied, ['lucy list\nlucy up']);
        assert.equal(button.textContent, 'Copied');
        assert.ok(await waitFor(() => button.textContent === 'Copy'));
        assert.equal(document.body.children.length, 1, 'nothing is left in the page');
        await view.unmount();
        view.container.remove();
    });

    test(`on ${page}, a browser that refuses shows "Failed", never "Copied"`, async () => {
        const copied = fakeClipboard({ api, refused: true });
        const view = await render(element);
        const button = view.container.querySelector('button')!;
        await click(button);
        assert.deepEqual(copied, []);
        assert.equal(button.textContent, 'Failed');
        await view.unmount();
        view.container.remove();
    });
}

test('a slow first copy does not replace the result of a later one', async () => {
    fakeClipboard({ refused: true });
    const answers: ((copied: boolean) => void)[] = [];
    const writeText = () => new Promise<void>((resolve, reject) => answers.push((copied) => (copied ? resolve() : reject(new Error('NotAllowedError')))));
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    const view = await render(element);
    const button = view.container.querySelector('button')!;
    await click(button);
    await click(button);
    await act(async () => answers[1](false));
    await act(async () => answers[0](true));
    assert.equal(button.textContent, 'Failed');
    await view.unmount();
});

test('a screen reader hears what the button copies, then the result', async () => {
    fakeClipboard();
    const view = await render(element);
    const button = view.container.querySelector('button')!;
    const status = view.container.querySelector('[role=status]')!;
    assert.deepEqual([button.getAttribute('aria-label'), status.textContent], ['Copy commands', '']);
    await click(button);
    assert.deepEqual([button.getAttribute('aria-label'), status.textContent], ['Copied commands', 'Copied']);
    await view.unmount();
});

test('the theme window copies the theme template it also downloads', async () => {
    const copied = fakeClipboard();
    const view = await render(React.createElement(AdvancedCssTab, {
        customCss: '', onApplyCss: () => {}, onClearCss: () => {}, onInspectCss: () => { throw new Error('unused'); },
        onLoadUrl: () => Promise.reject(), onLoadFile: () => Promise.reject(), onExportTemplate: () => {},
    }));
    await click(view.container.querySelector<HTMLElement>('[aria-label="Copy theme template"]')!);
    assert.deepEqual(copied, [LUCY_THEME_TEMPLATE_CSS]);
    await view.unmount();
});

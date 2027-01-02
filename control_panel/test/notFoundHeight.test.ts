/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { Page } from '../src/Components/Page.tsx';
import { NotFound } from '../src/Pages/NotFound.tsx';

const noMatch = window.matchMedia;

for (const [screen, minWidths] of [['phone', /^$/], ['tablet', /min-width: ?(576|768)px/], ['desktop', /min-width/]] as const) {
    test(`on a ${screen}, the 404 page fills what the padding of the page leaves`, async () => {
        window.matchMedia = ((query: string) => ({ ...noMatch(query), matches: minWidths.test(query) })) as typeof window.matchMedia;
        const view = await render(React.createElement(MemoryRouter, null, React.createElement(Page, null, React.createElement(NotFound))));
        const main = view.container.querySelector<HTMLElement>('main main')!;
        const padding = parseInt(main.parentElement!.style.padding);
        assert.equal(padding, { phone: 8, tablet: 12, desktop: 23 }[screen]);
        const taken = [...main.style.minHeight.matchAll(/([\d.]+)px/g)].reduce((sum, [, px]) => sum + Number(px), 0);
        assert.equal(taken, padding * 2, main.style.minHeight);
        await view.unmount();
        window.matchMedia = noMatch;
    });
}

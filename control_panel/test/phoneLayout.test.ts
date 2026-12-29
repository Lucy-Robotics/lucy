import './withoutMessageChannel.ts';
import { render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { Page } from '../src/Components/Page.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';

globalThis.Event = window.Event;
const phoneMatchMedia = window.matchMedia;
const desktopMatchMedia = (query: string) => ({ ...phoneMatchMedia(query), matches: /min-width/.test(query) });

async function renderControlPage(desktop: boolean) {
    window.matchMedia = desktop ? desktopMatchMedia as typeof window.matchMedia : phoneMatchMedia;
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null,
            React.createElement(Page, { title: true, showHeader: true }, React.createElement(RobotControlPanel))))));
    await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
    await ros.receive('/lucy/robots', { active: 'inmoov_urdf', available: ['inmoov_urdf'] });
    const toolbar = () => page.container.querySelector('.viewer-toolbar');
    await waitFor(() => !!toolbar());
    const siblings = [...toolbar()!.parentElement!.children];
    const result = { toolbarIndex: siblings.indexOf(toolbar()!), siblingCount: siblings.length, text: page.container.textContent! };
    await page.unmount();
    await ros.setConnection('disconnected');
    window.matchMedia = phoneMatchMedia;
    return result;
}

test('on a phone the header has no title and the launch toolbar sits under the 3D view', async () => {
    const { toolbarIndex, siblingCount, text } = await renderControlPage(false);
    assert.equal(toolbarIndex, siblingCount - 1);
    assert.doesNotMatch(text, /CONTROL PANEL/);
});

test('on a desktop the header keeps its title and the launch toolbar sits above the 3D view', async () => {
    const { toolbarIndex, text } = await renderControlPage(true);
    assert.equal(toolbarIndex, 0);
    assert.match(text, /CONTROL PANEL/);
});

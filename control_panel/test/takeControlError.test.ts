import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG } from './fixtures/backendReplies.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';

const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };

async function renderControlPage(services: Record<string, unknown>, stackStatus = RUNNING) {
    const ros = fakeRosConnection({ services });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', stackStatus);
    const toggle = () => page.container.querySelector<HTMLButtonElement>('button[aria-label="Control Robot"]');
    const error = () => page.container.querySelector('.viewer-toolbar-alerts .control-error');
    await waitFor(() => !!toggle());
    const done = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    };
    return { toggle, error, done };
}

test('a refused take control says why, left of the button, and the next attempt clears it', async () => {
    const { toggle, error, done } = await renderControlPage({
        '/lucy/control': { success: false, message: 'the arm is not answering, check its USB cable' },
    });
    await act(async () => toggle()!.click());
    assert.ok(await waitFor(() => !!error()));
    assert.equal(error()!.textContent, 'The arm is not answering, check its USB cable');
    assert.ok(error()!.closest('.viewer-toolbar-alerts')!.nextElementSibling!.contains(toggle()));
    await act(async () => toggle()!.click());
    assert.equal(error(), null);
    await done();
});

test('a control service that never answers ends in a timeout message', async () => {
    const { toggle, error, done } = await renderControlPage({});
    await act(async () => toggle()!.click());
    assert.ok(await waitFor(() => !!error(), 5000));
    assert.equal(error()!.textContent, 'Lucy did not answer within 3 s');
    assert.equal(toggle()!.getAttribute('aria-busy'), 'false');
    await done();
});

test('take control is greyed out with the reason while the stack is not ready', async () => {
    const { toggle, error, done } = await renderControlPage({}, { ...RUNNING, ready: false, index: 7, label: 'Activating controllers' });
    assert.equal(toggle()!.disabled, true);
    assert.equal(error()!.textContent, 'Lucy is not ready (Activating controllers)');
    await done();
});

test('a configuration that does not load is said in the toolbar, with Retry, and keeps take control away', async () => {
    let isBroken = true;
    const { toggle, done } = await renderControlPage({
        '/config/get': () => (isBroken ? { success: false, message: 'active.yaml is not valid' } : HARDWARE_CONFIG()),
    });
    const notice = () => document.querySelector('.viewer-toolbar-alerts .wait-problem');
    assert.ok(await waitFor(() => !!notice()));
    assert.match(notice()!.textContent!, /Robot configuration not loaded/);
    assert.equal(toggle()!.disabled, true);
    isBroken = false;
    await act(async () => notice()!.querySelector('button')!.click());
    assert.ok(await waitFor(() => !toggle()!.disabled));
    assert.equal(notice(), null);
    await done();
});

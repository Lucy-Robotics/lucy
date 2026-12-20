import './withoutMessageChannel.ts';
import { act, render, renderHook, waitFor } from './react-harness.ts';
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { startConfigurePipeline } from '../src/Services/ros/handlers/ConfigurePipeline.handler.ts';
import { HardwareConfigHandler } from '../src/Services/ros/handlers/HardwareConfig.handler.ts';
import { useRosConnection } from '../src/hooks/useRosConnection.hook.ts';
import Configuration from '../src/Pages/Configuration.tsx';

window.matchMedia = ((query: string) => ({
    matches: true, media: query, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {},
})) as unknown as typeof window.matchMedia;

// Calls the fake bridge leaves unanswered hold their timeout timers.
after(() => setImmediate(() => process.exit()));

const CALIBRATION_STATUS = '/lucy/calibration/status';

async function openConfiguration() {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const { container, unmount } = await render(React.createElement(MemoryRouter, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(Configuration))));
    await ros.receive(CALIBRATION_STATUS, { phase: 'idle', health: [{ id: 'bus', required: true, ok: true, label: 'Bus' }] });
    const button = (label: string) =>
        [...container.querySelectorAll('button')].find((b) => b.textContent?.includes(label)) as HTMLButtonElement | undefined;
    const isShown = (element: Element | null | undefined) => {
        for (let el = element as HTMLElement | null | undefined; el; el = el.parentElement) {
            if (el.style.display === 'none') return false;
        }
        return !!element;
    };
    return {
        ros,
        button,
        openTab: (label: string) => act(async () =>
            [...container.querySelectorAll<HTMLElement>('[role=tab]')].find((tab) => tab.textContent === label)!.click()),
        wizardShown: () => isShown(container.querySelector('[data-testid=calibration-wizard]')),
        connectionScreenShown: () => /LUCY IS STARTING…/.test(container.textContent!) && isShown(button('CONNECT')),
        close: async () => {
            await unmount();
            await ros.setConnection('disconnected');
        },
    };
}

test('losing the connection replaces the configuration page with the connection screen until it returns', async () => {
    const page = await openConfiguration();
    assert.equal(page.wizardShown(), true);
    assert.equal(page.connectionScreenShown(), false);

    await page.ros.setConnection('disconnected');
    assert.equal(page.connectionScreenShown(), true);
    assert.equal(page.wizardShown(), false);

    await page.ros.setConnection('connected');
    assert.equal(page.connectionScreenShown(), false);
    assert.equal(page.wizardShown(), true);
    await page.close();
});

test('a page opened while connected never renders as disconnected first', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const renders: boolean[] = [];
    const { unmount } = await renderHook(() => renders.push(useRosConnection().isConnected), undefined);
    assert.ok(renders.every(Boolean), `renders: ${renders}`);
    await unmount();
    await ros.setConnection('disconnected');
});

test('a hardware configuration request cut off by a lost connection fails at once', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const listed = assert.rejects(HardwareConfigHandler.listConfigs(), /connection.*lost/i);
    await ros.setConnection('disconnected');
    await listed;
});

test('a lost connection closes the open dialog and keeps the unsaved configuration edits', async () => {
    const page = await openConfiguration();
    await page.openTab('Manual Configuration');
    const enabledSwitch = () => document.querySelector<HTMLElement>('.hardware-config-ant-switch');
    await waitFor(() => !!enabledSwitch());
    await act(async () => enabledSwitch()!.click());
    const edited = () => /UNSAVED EDITS/.test(document.body.textContent!);
    assert.equal(edited(), true);
    const saveDialogOpen = () => /SAVE CONFIGURATION/.test(document.body.textContent!);
    await act(async () => page.button('SAVE CONFIG')!.click());
    assert.equal(saveDialogOpen(), true);

    await page.ros.setConnection('disconnected');
    assert.equal(saveDialogOpen(), false, 'no dialog covers the connection screen');
    await page.ros.setConnection('connected');
    assert.equal(edited(), true);
    await page.close();
});

test('a calibration command cut off by a lost connection does not lock the wizard', async () => {
    const page = await openConfiguration();
    await act(async () => page.button('Start calibration')!.click());
    assert.equal(page.button('Start calibration')!.disabled, true, 'busy while the command is unanswered');

    await page.ros.setConnection('disconnected');
    await page.ros.setConnection('connected');
    assert.equal(page.button('Start calibration')!.disabled, false);
    await page.close();
});

test('the hidden wizard sends no calibration command while the connection is lost', async () => {
    const page = await openConfiguration();
    const pressEnter = () => act(async () => window.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter' })));
    const commands = () => page.ros.operations().filter((operation) => operation.includes('calibration/command')).length;
    await page.ros.setConnection('disconnected');
    await pressEnter();
    assert.equal(commands(), 0);

    await page.ros.setConnection('connected');
    await pressEnter();
    assert.equal(commands(), 1);
    await page.close();
});

test('a configuration pipeline cut off by a lost connection fails and can be started again', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const goal = { robot_package: 'inmoov_urdf', mapping_file: '', boards_to_flash: [], dry_run: true, build_only: false };
    const outcome = async (run: ReturnType<typeof startConfigurePipeline>) =>
        Promise.race([run.promise.then(() => 'done', (e: Error) => e.message), new Promise((r) => setTimeout(r, 50, 'pending'))]);

    const first = outcome(startConfigurePipeline(goal));
    await ros.setConnection('disconnected');
    assert.match(String(await first), /connection.*lost/i);

    await ros.setConnection('connected');
    const second = startConfigurePipeline(goal);
    assert.equal(await outcome(second), 'pending');
    second.abort();
    await ros.setConnection('disconnected');
});

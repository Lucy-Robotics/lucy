import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';

const ACTIVE = '/lucy/active_client';
const BLOCKED = '/lucy/control_blocked';
const NO_POWER = 'servos are not powered, connect the power supply';
const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };

async function openControlPage() {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', RUNNING);
    await ros.receive('/lucy/robots', { active: 'inmoov_urdf', available: ['inmoov_urdf'] });
    await waitFor(() => !!page.container.querySelector('.robot-menu-btn'));
    const button = (label: string) =>
        [...document.querySelectorAll('button')].find((b) => b.textContent?.includes(label) || b.ariaLabel === label);
    return {
        ros,
        button,
        lost: () => document.querySelector('.lucy-movable-modal')?.textContent ?? '',
        press: (label: string) => act(async () => button(label)!.click()),
        close: async () => {
            await page.unmount();
            await ros.setConnection('disconnected');
            ControlModeHandler.cleanup();
        },
    };
}

async function openInControl() {
    sessionStorage.clear();
    const page = await openControlPage();
    await page.ros.receive(ACTIVE, ControlModeHandler.getInstance().clientId);
    assert.equal(page.lost(), '');
    return page;
}

test('losing the motor power says why until the user closes it', async () => {
    const page = await openInControl();
    await page.ros.receive(BLOCKED, NO_POWER);
    await page.ros.receive(ACTIVE, '');
    assert.match(page.lost(), /CONTROL LOST.*Servos are not powered/);
    assert.equal(page.button('Retake Control')!.disabled, true);

    await page.ros.receive(BLOCKED, '');
    assert.match(page.lost(), /Servos are not powered/);
    assert.equal(page.button('Retake Control')!.disabled, false);
    await page.press('Close CONTROL LOST');
    assert.equal(page.lost(), '');
    await page.close();
});

test('a reason that arrives after the loss replaces the unexplained one', async () => {
    const page = await openInControl();
    await page.ros.receive(ACTIVE, '');
    assert.match(page.lost(), /stopped hearing from this page/);
    await page.ros.receive(BLOCKED, NO_POWER);
    assert.match(page.lost(), /Servos are not powered/);
    await page.close();
});

test('losing the connection says so over the connection screen', async () => {
    const page = await openInControl();
    await page.ros.setConnection('disconnected');
    assert.match(page.lost(), /CONTROL LOST.*connection with Lucy was lost/);
    await page.close();
});

test('another client taking control still reads control taken', async () => {
    const page = await openInControl();
    await page.ros.receive(ACTIVE, 'another-panel');
    assert.match(page.lost(), /CONTROL TAKEN.*Another connected client/);
    await page.close();
});

test('releasing control on purpose shows nothing, now or after a reload', async () => {
    const page = await openInControl();
    ControlModeHandler.getInstance().releaseControl();
    await page.ros.receive(ACTIVE, '');
    assert.equal(page.lost(), '');
    await page.close();

    const reloaded = await openControlPage();
    assert.equal(reloaded.lost(), '');
    await reloaded.close();
});

test('a loss nobody closed is back after a reload', async () => {
    const page = await openInControl();
    await page.ros.receive(BLOCKED, NO_POWER);
    await page.ros.receive(ACTIVE, '');
    await page.close();

    const reloaded = await openControlPage();
    assert.match(reloaded.lost(), /CONTROL LOST.*Servos are not powered/);
    await reloaded.close();
});

test('reloading the page while in control is reported when it comes back', async () => {
    const page = await openInControl();
    const stored = sessionStorage.getItem('lucy_control_lost')!;
    await page.close();
    sessionStorage.setItem('lucy_control_lost', stored);

    const reloaded = await openControlPage();
    assert.match(reloaded.lost(), /CONTROL LOST.*page was reloaded/);
    await reloaded.close();
});

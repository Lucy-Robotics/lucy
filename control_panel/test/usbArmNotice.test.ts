import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { describeRobot } from './describeRobot.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { completeTour, replayTour } from '../src/features/controlTour/tourCompletion.ts';
import { USB_ARM_TOPIC } from '../src/hooks/useUsbArm.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';

const drivenBy = (plugin: string) => `<robot name="arm"><ros2_control><hardware><plugin>${plugin}</plugin></hardware></ros2_control></robot>`;

Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });

// jsdom is too slow with the whole stylesheet: only the rules of the notice.
const style = document.createElement('style');
style.textContent = readFileSync(new URL('../src/index.css', import.meta.url), 'utf8').match(/^\.toolbar-notice.*?^}/gms)!.join('\n');

async function renderRunning({ backend = 'emulator', backends = ['emulator', 'hardware'], services = {} } = {}) {
    document.head.append(style);
    sessionStorage.clear();
    await act(async () => completeTour());
    const ros = fakeRosConnection({ services });
    ros.bridge.connect = (async () => undefined) as typeof ros.bridge.connect;
    ros.bridge.disconnect = () => undefined;
    const lucyd = fakeLucyd(backends);
    await lucyd.setUnit(`lucy.${backend}@inmoov_urdf`, 'active');
    const mount = () => render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(RobotControlPanel))))));
    let page = await mount();
    const button = (label: string) => page.container.querySelector<HTMLButtonElement>(`[aria-label^="${label}"]`);
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Robot: ')?.textContent === 'InMoov'));
    const notice = () => {
        const shown = page.container.querySelector<HTMLElement>('.viewer-toolbar-alerts .toolbar-notice');
        return shown && getComputedStyle(shown).display !== 'none' ? shown : null;
    };
    return {
        ros, lucyd, button, notice,
        plug: (arm: string, plugged_at: number) => ros.receive(USB_ARM_TOPIC, { arm, plugged_at }),
        connect: () => [...notice()!.querySelectorAll('button')].find(({ textContent }) => textContent === 'Connect')!,
        reopen: async () => {
            await page.unmount();
            page = await mount();
            assert.ok(await waitFor(() => button('Robot: ')?.textContent === 'InMoov'));
        },
        close: async () => {
            await page.unmount();
            await ros.setConnection('disconnected');
            lucyd.restore();
            style.remove();
        },
    };
}

test('an arm plugged in beside the emulator is offered by its name, or as a USB arm when Lucy does not know it', async () => {
    const { plug, notice, close } = await renderRunning();
    assert.equal(notice(), null);
    await plug('follower', 1);
    assert.equal(notice()!.textContent, 'InMoov detectedConnect');
    await plug('unknown', 2);
    assert.equal(notice()!.textContent, 'USB arm detectedConnect');
    await plug('', 2);
    assert.equal(notice(), null);
    await close();
});

test('Connect switches the running robot to the hardware backend, without taking control', async () => {
    const { plug, connect, lucyd, ros, close } = await renderRunning();
    await plug('follower', 1);
    await act(async () => connect().click());
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf']);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands().slice(1), ['start lucy.hardware@inmoov_urdf']);
    assert.deepEqual(ros.serviceCalls('/lucy/control'), []);
    await close();
});

test('a dismissed arm stays hidden, also after another page, until an arm is plugged in again', async () => {
    const { plug, notice, reopen, close } = await renderRunning();
    await plug('follower', 1);
    await act(async () => notice()!.querySelector<HTMLButtonElement>('[aria-label="Dismiss"]')!.click());
    assert.equal(notice(), null);
    await reopen();
    await plug('follower', 1);
    assert.equal(notice(), null);
    await plug('', 1);
    await plug('follower', 2);
    assert.ok(notice());
    await close();
});

test('nothing is offered on the hardware backend, nor when it is not installed', async () => {
    for (const running of [{ backend: 'hardware' }, { backends: ['emulator', 'simulation'] }]) {
        const { plug, notice, close } = await renderRunning(running);
        await plug('follower', 1);
        assert.equal(notice(), null);
        await close();
    }
});

test('the offer waits for the end of the tour', async () => {
    const { plug, notice, close } = await renderRunning();
    await act(async () => replayTour());
    await plug('follower', 1);
    assert.equal(notice(), null);
    await act(async () => completeTour());
    assert.ok(notice());
    await close();
});

test('an alert of the toolbar takes the place of the offer', async () => {
    const { plug, notice, button, close } = await renderRunning({ services: { '/lucy/control': { success: false, message: 'refused' } } });
    await plug('follower', 1);
    assert.ok(notice());
    await describeRobot(drivenBy('lucy_emulator_control/EmulatorSystem'));
    assert.ok(await waitFor(() => !button('Control Robot')!.disabled));
    await act(async () => button('Control Robot')!.click());
    assert.ok(await waitFor(() => document.querySelector('.control-error')?.textContent === 'Refused'));
    assert.equal(notice(), null);
    await describeRobot(null);
    await close();
});

test('no arm is offered while the robot that answers is not the one lucyd runs', async () => {
    const { plug, notice, close } = await renderRunning();
    await plug('follower', 1);
    assert.ok(notice());
    await describeRobot(drivenBy('lucy_ros2_control_hardware/LucySystemHardware'));
    assert.ok(await waitFor(() => /Not your robot/.test(document.body.textContent!)));
    assert.equal(notice(), null);
    await describeRobot(null);
    await close();
});

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection, HARDWARE_YAML } from './fakeRosConnection.ts';
import { GettingStartedModal } from '../src/Components/GettingStartedModal.tsx';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { completeTour, isTourCompleted, replayTour } from '../src/features/controlTour/tourCompletion.ts';
import { backdropPath, dialogPosition } from '../src/features/controlTour/tourLayout.ts';
import { ControlTour } from '../src/features/controlTour/ControlTour.tsx';
import { TourDialog } from '../src/features/controlTour/TourDialog.tsx';
import { tourStep } from '../src/features/controlTour/tourSteps.ts';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';

Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });

const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };
const START = { hasRobot: true, hasSliders: true, isControlling: false, hasControlled: false, hasMoved: false, hasReleased: false, hasTriedBackends: true, hasTriedRobots: true };

const title = () => document.querySelector('#control-tour-title')?.textContent ?? null;
const position = () => document.querySelector('.control-tour-heading span')?.textContent ?? null;
const tourButton = (name: string) => [...document.querySelectorAll<HTMLButtonElement>('.control-tour button')].find((button) => button.textContent === name)!;
const press = (key: string) => act(async () => {
    window.dispatchEvent(new window.KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
});

async function renderPage(hardwareYaml = HARDWARE_YAML, isReady = () => !!document.querySelector('.joint-control-card input')) {
    const ros = fakeRosConnection({ hardwareYaml });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', RUNNING);
    assert.ok(await waitFor(isReady));
    const moveJoint = () => act(async () => {
        const input = page.container.querySelector<HTMLInputElement>('.joint-control-card input')!;
        Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(input, '10');
        input.dispatchEvent(new window.Event('input', { bubbles: true }));
    });
    return {
        ros,
        moveJoint,
        setController: (id: string) => ros.receive('/lucy/active_client', id),
        close: async () => {
            await page.unmount();
            await ros.receive('/lucy/active_client', '');
            await ros.setConnection('disconnected');
            document.body.innerHTML = '';
        },
    };
}

test('the step follows what the robot and the user really did', () => {
    assert.equal(tourStep({ ...START, hasRobot: false }), 'robot');
    assert.equal(tourStep(START), 'control');
    assert.equal(tourStep({ ...START, isControlling: true, hasControlled: true }), 'move');
    assert.equal(tourStep({ ...START, hasControlled: true }), 'control', 'control lost before moving');
    assert.equal(tourStep({ ...START, isControlling: true, hasControlled: true, hasMoved: true }), 'release');
    assert.equal(tourStep({ ...START, hasControlled: true, hasMoved: true }), 'done');
});

test('the switches come after the release, and stay there once control is gone', () => {
    const released = { ...START, hasReleased: true };
    assert.equal(tourStep({ ...released, hasTriedBackends: false, hasTriedRobots: false }), 'switch-backend');
    assert.equal(tourStep({ ...released, hasTriedRobots: false }), 'switch-robot');
    assert.equal(tourStep(released), 'done');
    assert.equal(tourStep({ ...released, hasRobot: false }), 'robot', 'a failed switch leaves no robot');
});

test('a robot without joint sliders skips the move step', () => {
    assert.equal(tourStep({ ...START, hasSliders: false, isControlling: true, hasControlled: true }), 'release');
    assert.equal(tourStep({ ...START, hasSliders: false, hasControlled: true }), 'done');
});

test('the backdrop leaves a chamfered hole over each target', () => {
    const target = { left: 100, top: 50, right: 200, bottom: 90 };
    assert.equal(backdropPath([], { width: 800, height: 600 }), 'path(evenodd, "M0 0H800V600H0Z")');
    assert.equal(backdropPath([target], { width: 800, height: 600 }), 'path(evenodd, "M0 0H800V600H0ZM94 44H194L206 56V96H106L94 84Z")');
});

test('on a phone the dialog goes to the top when its target is at the bottom', () => {
    const phone = { width: 390, height: 844 };
    const at = (top: number) => dialogPosition('move', [{ left: 20, top, right: 370, bottom: top + 100 }], phone, true);
    assert.equal(at(300).top, undefined);
    assert.equal(at(700).top, 16);
    const small = { width: 320, height: 256 };
    assert.equal(dialogPosition('control', [{ left: 20, top: 200, right: 300, bottom: 244 }], small, true).top, 16);
});

test('the dialog stands next to the control button', () => {
    const button = { left: 1024, top: 71, right: 1242, bottom: 115 };
    const onPhone = { left: 149, top: 283, right: 368, bottom: 327 };
    for (const step of ['control', 'release'] as const) {
        const { left, top, transform } = dialogPosition(step, [button], { width: 1280, height: 800 }, false);
        assert.deepEqual({ left, top, transform }, { left: 1000, top: 71, transform: 'translateX(-100%)' });
        assert.equal(dialogPosition(step, [onPhone], { width: 390, height: 844 }, true).top, 351);
    }
});

test('the dialog leaves room for the open menu it points at', () => {
    const menu = { left: 563, top: 76, right: 668, bottom: 110 };
    const { left, top } = dialogPosition('switch-backend', [menu], { width: 1280, height: 800 }, false);
    assert.deepEqual({ left, top }, { left: 764, top: 76 });
});

test('a first visit is guided from take control to the end, and only once', async () => {
    localStorage.clear();
    const { ros, moveJoint, setController, close } = await renderPage();
    assert.ok(await waitFor(() => title() === 'Take control'));
    assert.equal(position(), '1/3', 'a robot already runs: choosing one is not a step');
    assert.deepEqual(ros.operations().filter((operation) => operation.includes('/lucy/control ') || operation.endsWith('/lucy/control')), []);

    await setController(ControlModeHandler.getInstance().clientId);
    assert.ok(await waitFor(() => title() === 'Move a joint'));
    await moveJoint();
    assert.equal(title(), 'Move a joint', 'time to watch the robot move');
    assert.ok(await waitFor(() => title() === 'Release control'));

    await setController('');
    assert.ok(await waitFor(() => title() === 'You are ready'));
    assert.equal(isTourCompleted(), false);
    await act(async () => tourButton('Finish').click());
    assert.equal(title(), null);
    assert.equal(isTourCompleted(), true);

    await act(async () => replayTour());
    assert.equal(title(), 'Take control', 'the replay forgets the previous tour');
    await close();
});

test('after the release, the tour goes through a backend switch and a robot switch', async () => {
    localStorage.clear();
    const { ros, moveJoint, setController, close } = await renderPage();
    const running = { ...RUNNING, backend: 'emulator', backends: ['emulator', 'gazebo'] };
    await ros.receive('/lucy/stack_status', running);
    await ros.receive('/lucy/robots', { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf'], names: {} });
    await setController(ControlModeHandler.getInstance().clientId);
    assert.ok(await waitFor(() => title() === 'Move a joint'));
    await moveJoint();
    await setController('');
    assert.ok(await waitFor(() => title() === 'Switch backend'));
    assert.equal(position(), '4/5');

    await ros.receive('/lucy/stack_status', { ...running, backend: 'gazebo' });
    assert.ok(await waitFor(() => title() === 'Switch robot'));
    assert.equal(position(), '5/5');
    await ros.receive('/lucy/stack_status', running);
    assert.equal(title(), 'Switch robot', 'a backend already tried is not asked again');
    await act(async () => tourButton('Next').click());
    assert.equal(title(), 'You are ready');
    await close();
});

test('with one robot and one backend installed, the switch steps tell how to add others', async () => {
    localStorage.clear();
    const { ros, moveJoint, setController, close } = await renderPage();
    await ros.receive('/lucy/stack_status', { ...RUNNING, backend: 'emulator', backends: ['emulator'] });
    await ros.receive('/lucy/robots', { active: 'inmoov_urdf', available: ['inmoov_urdf'], supported: ['inmoov_urdf', 'marty_urdf'], names: {} });
    await setController(ControlModeHandler.getInstance().clientId);
    assert.ok(await waitFor(() => title() === 'Move a joint'));
    await moveJoint();
    await setController('');
    assert.ok(await waitFor(() => title() === 'Switch backend'));
    assert.match(document.querySelector('.control-tour')!.textContent!, /Manage backends/);
    await act(async () => tourButton('Next').click());
    assert.equal(title(), 'Switch robot');
    assert.match(document.querySelector('.control-tour')!.textContent!, /Manage robots/);
    await close();
});

test('Skip tour and Escape both end the tour', async () => {
    for (const leave of [() => act(async () => tourButton('Skip tour').click()), () => press('Escape')]) {
        localStorage.clear();
        const { close } = await renderPage();
        assert.ok(await waitFor(() => title() === 'Take control'));
        await leave();
        assert.equal(title(), null);
        assert.equal(isTourCompleted(), true);
        await close();
    }
});

test('the tour stays out of the way while control is unavailable', async () => {
    localStorage.clear();
    const { ros, close } = await renderPage();
    assert.ok(await waitFor(() => title() === 'Take control'));
    await ros.receive('/lucy/control_blocked', 'the arm is not answering');
    assert.ok(await waitFor(() => title() === null));
    assert.equal(isTourCompleted(), false);
    await ros.receive('/lucy/control_blocked', '');
    assert.ok(await waitFor(() => title() === 'Take control'));
    await close();
});

test('a user who completed the previous guide does not see the tour', async () => {
    localStorage.clear();
    completeTour();
    assert.equal(localStorage.getItem('gettingStartedCompleted'), 'true');
    const { close } = await renderPage();
    assert.equal(title(), null);
    await close();
});

test('a robot whose panel shows no joint slider is never asked to drag one', async () => {
    localStorage.clear();
    const { setController, close } = await renderPage(`${HARDWARE_YAML}\npanel_components:\n  - type: no_such_addon\n`, () => title() === 'Take control');
    assert.equal(document.querySelector('.joint-control-card'), null);
    await setController(ControlModeHandler.getInstance().clientId);
    assert.ok(await waitFor(() => title() === 'Release control'));
    await setController('');
    assert.ok(await waitFor(() => title() === 'You are ready'));
    await close();
});

test('Read getting started on the last screen ends the tour and opens the guide', async () => {
    const closed: string[] = [];
    const view = await render(React.createElement(React.Fragment, null,
        React.createElement(TourDialog, { step: 'done', content: { title: 'You are ready' }, position: null, onNext: () => undefined, onClose: () => closed.push('tour') }),
        React.createElement(GettingStartedModal)));
    const guide = () => /Welcome to the Lucy control panel/.test(document.body.textContent!);
    assert.equal(guide(), false);
    await act(async () => tourButton('Read getting started').click());
    assert.deepEqual(closed, ['tour']);
    assert.ok(guide());
    await view.unmount();
    view.container.remove();
});

test('the backdrop of the last screen covers a window that grows', async () => {
    const { container, unmount } = await render(React.createElement(TourDialog, { step: 'done', content: { title: 'You are ready' }, position: null, onNext: () => undefined, onClose: () => undefined }));
    const backdrop = () => document.querySelector<HTMLElement>('.control-tour-backdrop')!.style.clipPath;
    const [width, height] = [window.innerWidth, window.innerHeight];
    Object.assign(window, { innerWidth: width + 400, innerHeight: height + 300 });
    await act(async () => { window.dispatchEvent(new window.Event('resize')); });
    assert.equal(backdrop(), backdropPath([], { width: width + 400, height: height + 300 }));
    Object.assign(window, { innerWidth: width, innerHeight: height });
    await unmount();
    container.remove();
});

test('without a robot the tour counts choosing one, and keeps counting it afterwards', async () => {
    localStorage.clear();
    const state = { hasRobot: false, hasSliders: true, isControlling: false, jointMoves: 0, robot: '', backend: '', robotChoices: 2, backendChoices: 2, isPaused: false };
    const { rerender, container, unmount } = await render(React.createElement(ControlTour, state));
    assert.equal(title(), 'Choose a robot');
    assert.equal(position(), '1/6');
    await rerender(React.createElement(ControlTour, { ...state, hasRobot: true }));
    assert.equal(title(), 'Take control');
    assert.equal(position(), '2/6');
    await unmount();
    container.remove();
});

test('each switch passes its own step only, even while the robot has no name yet', async () => {
    localStorage.clear();
    const state = { hasRobot: true, hasSliders: false, isControlling: true, jointMoves: 0, robot: 'inmoov_urdf', backend: 'emulator', robotChoices: 2, backendChoices: 2, isPaused: false };
    const { rerender, container, unmount } = await render(React.createElement(ControlTour, state));
    const show = (change: Partial<typeof state>) => rerender(React.createElement(ControlTour, { ...state, isControlling: false, ...change }));
    await show({});
    assert.equal(title(), 'Switch backend');
    await show({ backend: 'gazebo', isPaused: true });
    assert.equal(title(), null);
    await show({ backend: 'gazebo', robot: '' });
    assert.equal(title(), 'Switch robot');
    await show({ backend: 'gazebo' });
    assert.equal(title(), 'Switch robot', 'the same robot came back');
    await show({ backend: 'gazebo', robot: 'marty_urdf' });
    assert.equal(title(), 'You are ready');
    await unmount();
    container.remove();
});

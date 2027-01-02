import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait, waitFor } from '@panel-test/react-harness.ts';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter, useNavigate } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { useModuleWindows, type ControlPage } from '@panel/features/panelModules.ts';
import { CONTROLLER_PATH } from '../phoneAddress.ts';

const LEADER = { enabled: true, device: '/dev/leader', calibrated: true, reading: true, available: true, problem: false, message: '' };

for (const [path, moves] of [['/', 1], [CONTROLLER_PATH, 0]] as const) {
    test(`a leader arm plugged in ${moves ? 'moves' : 'does not move'} the robot on ${path}`, async (t) => {
        const ros = fakeRosConnection();
        await ros.setConnection('connected');
        const published: Record<string, number>[] = [];
        let reasons: string[] = [];
        const page: ControlPage = {
            isSending: true,
            joints: [],
            loadPose: () => {},
            publishPose: (pose) => { published.push(pose); },
            moveJointFraction: () => {},
            drivingReasons: [],
        };
        const Page = () => {
            reasons = useModuleWindows(page).flatMap(({ drivingReason }) => drivingReason ?? []);
            return null;
        };
        const view = await render(React.createElement(MemoryRouter, { initialEntries: [path] },
            React.createElement(ActiveHardwareRosProvider, null, React.createElement(Page))));
        t.after(async () => {
            await view.unmount();
            await ros.setConnection('disconnected');
        });
        await ros.receive('/lucy/teleop_leader/status', LEADER);
        await ros.receiveMessage('/lucy/teleop_leader/joints', { name: ['Elbow'], position: [1] });
        assert.equal(published.length, moves);
        assert.equal(reasons.length, moves);
    });
}

const FAKES: Record<string, string> = {
    '@mediapipe/hands': `export const HAND_CONNECTIONS = [];
        export class Hands {
            setOptions() {}
            onResults(listener) { globalThis.seeHands = listener; }
            async close() {}
        }`,
    '@mediapipe/drawing_utils': 'export const drawConnectors = () => {}; export const drawLandmarks = () => {};',
    'react-webcam': 'export default function Webcam({ ref }) { ref.current = { video: { videoWidth: 640, videoHeight: 480 } }; return null; }',
};
registerHooks({
    resolve: (specifier, context, next) => (specifier in FAKES
        ? { url: `data:text/javascript,${encodeURIComponent(FAKES[specifier])}`, shortCircuit: true }
        : next(specifier, context)),
});

test('a hand the camera sees stops moving the robot once the gamepad covers the panel', async (t) => {
    const camera = globalThis as { seeHands?: (results: object) => void };
    t.mock.method(HTMLCanvasElement.prototype, 'getContext', () => ({ save() {}, clearRect() {}, drawImage() {}, restore() {} }));
    Object.assign(globalThis, { requestAnimationFrame: () => 0, cancelAnimationFrame: () => {} });
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const moved: string[] = [];
    const page: ControlPage = {
        isSending: true,
        joints: [],
        loadPose: () => {},
        publishPose: () => {},
        moveJointFraction: (_, name) => { moved.push(name); },
        drivingReasons: [],
    };
    let openHands = () => {};
    let goTo: (path: string) => unknown = () => {};
    const Page = () => {
        goTo = useNavigate();
        const hands = useModuleWindows(page).find(({ railItem }) => railItem.key === 'hands')!;
        openHands = () => hands.railItem.onClick?.();
        return React.createElement(React.Fragment, null, hands.window, hands.mobilePanel);
    };
    const view = await render(React.createElement(MemoryRouter, { initialEntries: ['/'] },
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(Page))));
    t.after(async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
    });
    const seeHand = async () => {
        await wait(250);
        moved.length = 0;
        const hand = Array.from({ length: 21 }, (_, i) => ({ x: i, y: i % 2, z: 0 }));
        await act(async () => camera.seeHands!({ multiHandLandmarks: [hand], multiHandedness: [{ label: 'Left' }] }));
        return moved.length;
    };

    await act(async () => openHands());
    assert.ok(await waitFor(() => !!camera.seeHands), 'the hand tracker is open');
    assert.ok(await seeHand() > 0, 'the hand moves the robot on the control page');
    await act(async () => { await goTo(CONTROLLER_PATH); });
    assert.equal(await seeHand(), 0, 'the hand moves nothing behind the gamepad');
    await act(async () => { await goTo('/'); });
    assert.ok(await seeHand() > 0, 'the hand moves the robot again back on the control page');
});

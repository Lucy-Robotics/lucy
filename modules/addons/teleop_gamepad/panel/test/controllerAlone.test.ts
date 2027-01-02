import '@panel-test/withoutMessageChannel.ts';
import { render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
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

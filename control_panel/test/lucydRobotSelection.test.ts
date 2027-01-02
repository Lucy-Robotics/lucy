import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeLucyd } from './fakeLucyd.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider, useRobotInstancesContext } from '../src/contexts/RobotInstancesContext.tsx';
import { useLucydRobotSelection } from '../src/hooks/useLucydRobotSelection.ts';

test('a backend left just as the old robot goes down is not started', async () => {
    const lucyd = fakeLucyd(['emulator', 'hardware', 'simulation']);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    let selection: ReturnType<typeof useLucydRobotSelection> = null;
    let hasPickedAgain = false;
    const Probe = () => {
        const { modules } = useRobotInstancesContext();
        selection = useLucydRobotSelection(false);
        const isOldRobotDown = modules.some(({ units }) => units.some(({ name, state }) => name === 'lucy.emulator@inmoov_urdf' && state === 'inactive'));
        // A layout effect runs where the click fell: after the commit, before the effect that starts the robot.
        React.useLayoutEffect(() => {
            if (!isOldRobotDown || hasPickedAgain) return;
            hasPickedAgain = true;
            selection!.selectBackend('gazebo');
        }, [isOldRobotDown]);
        return null;
    };
    const page = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(Probe))));
    assert.ok(await waitFor(() => selection?.robotPackage === 'inmoov_urdf'));
    await act(async () => selection!.selectBackend('hardware'));
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.ok(hasPickedAgain);
    assert.ok(await waitFor(() => lucyd.commands().some((command) => command.startsWith('start'))));
    const started = lucyd.commands().filter((command) => command.startsWith('start'));
    const backend = selection!.switchingBackend;
    await page.unmount();
    lucyd.restore();
    assert.deepEqual(started, ['start lucy.simulation@inmoov_urdf']);
    assert.equal(backend, 'gazebo');
});

test('the backends stay in one list, with their tags, when one carries more tags than the other', async () => {
    const lucyd = fakeLucyd(['hardware', 'simulation']);
    lucyd.tag('lucy.simulation@', ['robot', 'simulation', 'no-physics']);
    let selection: ReturnType<typeof useLucydRobotSelection> = null;
    const Probe = () => {
        selection = useLucydRobotSelection(false);
        return null;
    };
    const page = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(Probe))));
    assert.ok(await waitFor(() => selection !== null));
    const { stackStatus, backendTags } = selection!;
    await page.unmount();
    lucyd.restore();
    assert.deepEqual(stackStatus.backends, ['hardware', 'gazebo']);
    assert.deepEqual(backendTags, { hardware: ['robot'], gazebo: ['robot', 'simulation', 'no-physics'] });
});

import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, waitFor } from './react-harness.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider, useRobotInstancesContext } from '../src/contexts/RobotInstancesContext.tsx';

const Shown = () => {
    const { isClosed, status } = useRobotInstancesContext();
    return `${isClosed ? 'closed' : 'open'} ${status}`;
};

test('Lucy is closed from the moment lucyd says so until it answers again', async () => {
    const lucyd = fakeLucyd(['emulator']);
    const page = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(Shown))));
    const shows = (text: string) => waitFor(() => page.container.textContent === text);
    assert.ok(await shows('open connected'));
    await lucyd.shutDown();
    assert.equal(page.container.textContent, 'closed unreachable');
    assert.ok(await shows('open connected'), 'the page comes back when Lucy runs again');
    await page.unmount();
    lucyd.restore();
});

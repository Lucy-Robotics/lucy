import '@panel-test/withoutMessageChannel.ts';
import { render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import SensorDisplay from '../SensorDisplay.tsx';

test('losing the connection replaces the sensors page with the connection screen until it returns', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const { container, unmount } = await render(
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(SensorDisplay)));
    const connectionScreen = () => /LUCY IS STARTING…/.test(container.textContent!)
        && [...container.querySelectorAll('button')].some((button) => button.textContent === 'CONNECT');
    const selectorShown = () => !container.querySelector('.ant-select')!.closest('[style*="display: none"]');
    assert.deepEqual([connectionScreen(), selectorShown()], [false, true]);

    await ros.setConnection('disconnected');
    assert.deepEqual([connectionScreen(), selectorShown()], [true, false]);

    await ros.setConnection('connected');
    assert.deepEqual([connectionScreen(), selectorShown()], [false, true]);
    await unmount();
    await ros.setConnection('disconnected');
});

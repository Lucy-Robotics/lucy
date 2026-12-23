import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';

const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };

async function renderControlPage(streamVisible: boolean, services = {}) {
    localStorage.setItem('lucy_stream_visible', String(streamVisible));
    const ros = fakeRosConnection({ services });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', RUNNING);
    const button = (label: string) => page.container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
    await waitFor(() => !!(button('Show stream window') ?? button('Hide stream window')));
    return { ros, page, button };
}

test('the control page finds the stream feature: its button waits for a camera', async () => {
    const { ros, page, button } = await renderControlPage(false);
    assert.equal(button('Show stream window')!.disabled, true);
    // The group also names the other window features that are in the build.
    assert.match(button('Show stream window')!.closest('[role="group"]')!.getAttribute('aria-label')!, /stream$/i);
    assert.doesNotMatch(document.body.textContent!, /NO CAMERA IN THE ACTIVE/);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('a stream window left open reopens, and its button closes it for good', async () => {
    const { ros, page, button } = await renderControlPage(true);
    assert.match(document.body.textContent!, /NO CAMERA IN THE ACTIVE/);
    await act(async () => button('Hide stream window')!.click());
    assert.doesNotMatch(document.body.textContent!, /NO CAMERA IN THE ACTIVE/);
    assert.equal(localStorage.getItem('lucy_stream_visible'), 'false');
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('losing the robot closes the stream window', async () => {
    const { ros, page } = await renderControlPage(true);
    await ros.setConnection('disconnected');
    assert.equal(localStorage.getItem('lucy_stream_visible'), 'false');
    await page.unmount();
});

test('an image stream missing from the hardware config still shows once it publishes', async () => {
    const { ros, page, button } = await renderControlPage(true, {
        '/rosapi/topics_for_type': { topics: ['/device_camera/jpg', '/idle/jpg'] },
        '/rosapi/publishers': ({ topic }: { topic: string }) => ({ publishers: topic === '/device_camera/jpg' ? ['/device_camera'] : [] }),
    });
    await waitFor(() => !/NO CAMERA IN THE ACTIVE/.test(document.body.textContent!));
    assert.match(document.body.textContent!, /\/device_camera\/jpg/);
    assert.doesNotMatch(document.body.textContent!, /\/idle\/jpg/);
    assert.equal(ros.serviceCalls('/rosapi/topics_for_type')[0]!.type, 'sensor_msgs/msg/CompressedImage');
    assert.equal(button('Hide stream window')!.disabled, false);
    await page.unmount();
    await ros.setConnection('disconnected');
});

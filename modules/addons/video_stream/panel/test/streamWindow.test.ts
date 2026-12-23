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

test('a stream only the device publishes is enough to open the window', async () => {
    const { ros, page, button } = await renderControlPage(false, {
        '/rosapi/topics_for_type': { topics: ['/device_camera/jpg'] },
        '/rosapi/publishers': { publishers: ['/device_camera'] },
    });
    await waitFor(() => button('Show stream window')!.disabled === false);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('an image stream missing from the hardware config is offered, and opened only once chosen', async () => {
    const realWebSocket = globalThis.WebSocket;
    const opened: string[] = [];
    let closed = 0;
    globalThis.WebSocket = class { constructor(url: string) { opened.push(url); } close() { closed += 1; } send() {} } as unknown as typeof WebSocket;
    const { ros, page, button } = await renderControlPage(true, {
        '/rosapi/topics_for_type': { topics: ['/device_camera/jpg', '/idle/jpg'] },
        '/rosapi/publishers': ({ topic }: { topic: string }) => ({ publishers: topic === '/device_camera/jpg' ? ['/device_camera'] : [] }),
    });
    const menu = () => page.container.ownerDocument.querySelector<HTMLElement>('.lucy-movable-modal .ant-select')!;
    await waitFor(() => !menu().classList.contains('ant-select-disabled'));
    const noCamera = () => [...document.querySelectorAll('.lucy-movable-modal div')].some((div) => div.textContent === 'NO CAMERA');
    assert.ok(noCamera());
    assert.deepEqual(opened.filter((url) => url.includes('/stream/video')), []);
    assert.equal(ros.serviceCalls('/rosapi/topics_for_type')[0]!.type, 'sensor_msgs/msg/CompressedImage');
    assert.equal(button('Hide stream window')!.disabled, false);

    await act(async () => {
        menu().querySelector('.ant-select-selector')!.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
        await waitFor(() => !!document.querySelector('.ant-select-item-option[title="Device camera"]'));
        assert.equal(document.querySelector('.ant-select-item-option[title="Idle"]'), null);
        document.querySelector<HTMLElement>('.ant-select-item-option[title="Device camera"]')!.click();
    });
    await waitFor(() => opened.some((url) => url.includes('device_camera')));
    assert.ok(!noCamera());

    const pick = (title: string) => act(async () => {
        menu().querySelector('.ant-select-selector')!.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
        await waitFor(() => !!document.querySelector(`.ant-select-item-option[title="${title}"]`));
        document.querySelector<HTMLElement>(`.ant-select-item-option[title="${title}"]`)!.click();
    });
    await pick('No camera');
    await waitFor(() => closed === 1 && noCamera());
    await pick('Device camera');
    await waitFor(() => opened.filter((url) => url.includes('device_camera')).length === 2);
    await act(async () => button('Hide stream window')!.click());
    await waitFor(() => closed === 2);
    await page.unmount();
    await ros.setConnection('disconnected');
    globalThis.WebSocket = realWebSocket;
});

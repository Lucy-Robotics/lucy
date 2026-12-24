import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { StreamPlayerModal } from '../StreamPlayerModal.tsx';
import { CameraHandler } from '../Camera.handler.ts';
import { FRAME_SIZE_TOPIC, SET_PARAMETERS_ATOMICALLY_SERVICE } from '../useCameraFrameSize.ts';

const CAMERA_YAML = `
cameras:
  - { usb_camera: null, name: USB camera, compressed_topic: /ext_camera/jpg }
`;
const SIZES = [[1920, 1080], [1280, 720], [640, 480]];
let realWebSocket: typeof WebSocket;

before(() => {
    realWebSocket = globalThis.WebSocket;
    globalThis.WebSocket = class { close() {} send() {} } as unknown as typeof WebSocket;
});

after(() => {
    CameraHandler.cleanup();
    globalThis.WebSocket = realWebSocket;
});

async function renderStreamWindow(services: Record<string, unknown> = {}) {
    const ros = fakeRosConnection({ hardwareYaml: CAMERA_YAML, services: { '/rosapi/publishers': { publishers: ['/camera_publisher'] }, ...services } });
    await ros.setConnection('connected');
    const page = await render(React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(StreamPlayerModal, { isVisible: true, onClose: () => {} })));
    const menu = () => document.querySelector<HTMLInputElement>('input[aria-label="Camera resolution"]')!
        .closest<HTMLElement>('.ant-select')!;
    await waitFor(() => document.body.textContent!.includes('USB camera'));
    const choose = (size: string) => act(async () => {
        menu().querySelector('.ant-select-selector')!.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
        await waitFor(() => !!document.querySelector(`.ant-select-item-option[title="${size}"]`));
        document.querySelector<HTMLElement>(`.ant-select-item-option[title="${size}"]`)!.click();
    });
    const done = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    };
    return { ros, menu, choose, done };
}

test('the resolution menu shows the size the camera really gives', async () => {
    const view = await renderStreamWindow();
    assert.ok(view.menu().classList.contains('ant-select-disabled'));
    await view.ros.receive(FRAME_SIZE_TOPIC, { topic: '/ext_camera/jpg', width: 1280, height: 720, sizes: SIZES });
    assert.equal(view.menu().textContent, '1280x720');
    assert.ok(!view.menu().classList.contains('ant-select-disabled'));
    await view.ros.receive(FRAME_SIZE_TOPIC, { topic: '/ext_camera/jpg', width: 640, height: 480, sizes: SIZES });
    assert.equal(view.menu().textContent, '640x480');
    await view.done();
});

test('another camera than the publisher leaves the menu greyed', async () => {
    const view = await renderStreamWindow();
    await view.ros.receive(FRAME_SIZE_TOPIC, { topic: '/oak/rgb/image_raw/compressed', width: 1280, height: 720, sizes: SIZES });
    assert.ok(view.menu().classList.contains('ant-select-disabled'));
    await view.done();
});

test('choosing a size asks the camera for width and height at once, and shows its refusal', async () => {
    const reason = '/dev/video0 gave 1920x1080 for 640x480, kept 1280x720';
    const view = await renderStreamWindow({ [SET_PARAMETERS_ATOMICALLY_SERVICE]: { result: { successful: false, reason } } });
    await view.ros.receive(FRAME_SIZE_TOPIC, { topic: '/ext_camera/jpg', width: 1280, height: 720, sizes: SIZES });
    await view.choose('640x480');
    const [request] = view.ros.serviceCalls(SET_PARAMETERS_ATOMICALLY_SERVICE) as { parameters: { name: string; value: { integer_value: number } }[] }[];
    assert.deepEqual(request.parameters.map(({ name, value }) => [name, value.integer_value]), [['width', 640], ['height', 480]]);
    assert.ok(await waitFor(() => document.body.textContent!.includes(`⚠️ ${reason}`)));
    assert.equal(view.menu().textContent, '1280x720');
    await view.done();
});

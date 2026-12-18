import '@panel-test/react-harness.ts';
import { afterEach, beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import { CameraHandler, RECONNECT_MS } from '../Camera.handler.ts';

class FakeSocket {
    static opened: FakeSocket[] = [];
    binaryType = '';
    closed = false;
    sent: string[] = [];
    onmessage: ((event: { data: unknown }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor(readonly url: string) {
        FakeSocket.opened.push(this);
    }
    send(text: string) {
        this.sent.push(text);
    }
    close() {
        this.closed = true;
        this.onclose?.();
    }
    receive(bytes: number[]) {
        this.onmessage?.({ data: new Uint8Array(bytes).buffer });
    }
}

const FRONT = { id: 'front', name: 'Front', topic: '/front/compressed', messageType: 'sensor_msgs/msg/CompressedImage' };
const WRIST = { id: 'wrist', name: 'Wrist', topic: '/wrist/compressed', messageType: 'sensor_msgs/msg/CompressedImage' };
let realWebSocket: typeof WebSocket;

beforeEach(() => {
    realWebSocket = globalThis.WebSocket;
    FakeSocket.opened = [];
    globalThis.WebSocket = FakeSocket as unknown as typeof WebSocket;
});

afterEach(() => {
    CameraHandler.cleanup();
    globalThis.WebSocket = realWebSocket;
});

test('a viewer opens the video stream of its topic and gets the raw frame bytes', () => {
    const frames: number[][] = [];
    CameraHandler.getInstance().subscribeToCamera((data) => frames.push([...data]), FRONT);
    const socket = FakeSocket.opened[0];
    assert.match(socket.url, /\/api\/stream\/video\?topic=%2Ffront%2Fcompressed$/);
    assert.equal(socket.binaryType, 'arraybuffer');
    socket.receive([0xff, 0xd8, 1, 2]);
    assert.deepEqual(frames, [[0xff, 0xd8, 1, 2]]);
});

test('each frame is confirmed, so the next one can come', () => {
    CameraHandler.getInstance().subscribeToCamera(() => {}, FRONT);
    const socket = FakeSocket.opened[0];
    socket.receive([1]);
    socket.receive([2]);
    assert.deepEqual(socket.sent, ['', '']);
});

test('an empty frame raises the warning and the next real frame clears it', () => {
    const warnings: boolean[] = [];
    const camera = CameraHandler.getInstance();
    camera.setEmptyDataWarningCallback((on) => warnings.push(on));
    camera.subscribeToCamera(() => {}, FRONT);
    FakeSocket.opened[0].receive([]);
    FakeSocket.opened[0].receive([1]);
    assert.deepEqual(warnings, [true, false]);
});

test('switching the source closes the old stream and opens the new one', () => {
    const camera = CameraHandler.getInstance();
    camera.subscribeToCamera(() => {}, FRONT);
    camera.switchStreamSource(WRIST);
    assert.equal(FakeSocket.opened[0].closed, true);
    assert.match(FakeSocket.opened[1].url, /wrist/);
});

test('the last viewer leaving closes the stream for good', async () => {
    const camera = CameraHandler.getInstance();
    const viewer = () => {};
    camera.subscribeToCamera(viewer, FRONT);
    camera.unsubscribeFromCamera(viewer);
    await new Promise((resolve) => setTimeout(resolve, RECONNECT_MS + 50));
    assert.equal(FakeSocket.opened.length, 1);
    assert.equal(FakeSocket.opened[0].closed, true);
});

test('a stream the server dropped reopens after a second', async () => {
    CameraHandler.getInstance().subscribeToCamera(() => {}, FRONT);
    FakeSocket.opened[0].onclose?.();
    await new Promise((resolve) => setTimeout(resolve, RECONNECT_MS + 50));
    assert.equal(FakeSocket.opened.length, 2);
});

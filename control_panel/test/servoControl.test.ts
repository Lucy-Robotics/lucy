import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    CONTROL_REFUSED_REASON,
    CONTROL_TIMEOUT_REASON,
    ensureControl,
    releaseOwnControl,
    type ControlPort,
} from '../src/features/hardwareConfiguration/boards/servoControl.ts';

function fakePort(onTake: (port: FakePort) => void = () => undefined): FakePort {
    const changed = new Set<(id: string) => void>();
    const refused = new Set<(reason: string) => void>();
    const port: FakePort = {
        clientId: 'me',
        currentControllerId: '',
        taken: 0,
        released: 0,
        changed,
        refused,
        takeControl: () => {
            port.taken += 1;
            onTake(port);
        },
        releaseControl: () => {
            port.released += 1;
        },
        onControllerChanged: (callback) => {
            changed.add(callback);
            return () => changed.delete(callback);
        },
        onControlRefused: (callback) => {
            refused.add(callback);
            return () => refused.delete(callback);
        },
    };
    return port;
}

interface FakePort extends ControlPort {
    currentControllerId: string;
    taken: number;
    released: number;
    changed: Set<(id: string) => void>;
    refused: Set<(reason: string) => void>;
}

test('control already held is not asked for again', async () => {
    const port = fakePort();
    port.currentControllerId = 'me';
    assert.equal(await ensureControl(port), '');
    assert.equal(port.taken, 0);
});

test('control is taken and the promise resolves once this client is the active one', async () => {
    const port = fakePort((p) => p.changed.forEach((callback) => callback('me')));
    assert.equal(await ensureControl(port), '');
    assert.equal(port.taken, 1);
    assert.equal(port.changed.size, 0);
});

test('another client taking control does not count as ours', async () => {
    const port = fakePort((p) => p.changed.forEach((callback) => callback('someone')));
    assert.equal(await ensureControl(port, 20), CONTROL_TIMEOUT_REASON);
});

test('a refusal gives its reason, or a default one', async () => {
    const withReason = fakePort((p) => p.refused.forEach((callback) => callback('servos are not powered, connect the power supply')));
    assert.equal(await ensureControl(withReason), 'servos are not powered, connect the power supply');
    const bare = fakePort((p) => p.refused.forEach((callback) => callback('')));
    assert.equal(await ensureControl(bare), CONTROL_REFUSED_REASON);
});

test('a robot that never answers times out and leaves no listener behind', async () => {
    const port = fakePort();
    assert.equal(await ensureControl(port, 20), CONTROL_TIMEOUT_REASON);
    assert.equal(port.changed.size + port.refused.size, 0);
});

test('only control this client holds is released', () => {
    const mine = fakePort();
    mine.currentControllerId = 'me';
    releaseOwnControl(mine);
    assert.equal(mine.released, 1);
    const other = fakePort();
    other.currentControllerId = 'someone';
    releaseOwnControl(other);
    assert.equal(other.released, 0);
});

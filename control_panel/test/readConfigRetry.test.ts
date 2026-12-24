import './react-harness.ts';
import assert from 'node:assert/strict';
import { mock, test } from 'node:test';
import ROSLIB from 'roslib';
import { HardwareConfigHandler } from '../src/Services/ros/handlers/HardwareConfig.handler.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';

const settle = () => new Promise((resolve) => setImmediate(resolve));

function useBridge(answer: (call: number) => { result: boolean; values: unknown } | null) {
    let calls = 0;
    const ros = new ROSLIB.Ros({});
    ros.callOnConnection = ({ id }: { id: string }) => {
        const reply = answer(++calls);
        if (reply) queueMicrotask(() => ros.emit(id, reply));
    };
    (RosService.getInstance() as unknown as { ros: ROSLIB.Ros | null }).ros = ros;
    return () => calls;
}

test('a config read lost while the config node starts is asked again', async () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    const calls = useBridge((call) => (call === 1 ? null : { result: true, values: { success: true, config_name: 'active' } }));
    const reading = HardwareConfigHandler.getConfig('');
    mock.timers.tick(5_000);
    await settle();
    assert.equal((await reading).config_name, 'active');
    assert.equal(calls(), 2);
    mock.timers.reset();
});

test('a config read that never answers fails after 45 s', async () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    const calls = useBridge(() => null);
    const reading = assert.rejects(HardwareConfigHandler.getConfig(''), /timed out/);
    for (let elapsed = 0; elapsed < 45_000; elapsed += 5_000) {
        mock.timers.tick(5_000);
        await settle();
    }
    await reading;
    assert.equal(calls(), 9);
    mock.timers.reset();
});

test('a refused config read is not repeated', async () => {
    const calls = useBridge(() => ({ result: false, values: 'refused' }));
    await assert.rejects(HardwareConfigHandler.getConfig(''), /refused/);
    assert.equal(calls(), 1);
});

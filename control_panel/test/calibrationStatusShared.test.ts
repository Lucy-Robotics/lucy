import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeRosBridge } from './fakeRosBridge.ts';
import { useCalibrationSession } from '../src/features/hardwareConfiguration/calibration/useCalibrationSession.ts';
import { useCalibrationStatus } from '../src/hooks/useCalibrationStatus.hook.ts';

const COMMAND_SERVICE = '/lucy/calibration/command';

test('a calibration command answer reaches every reader of the calibration status', async () => {
    const ros = fakeRosBridge();
    await ros.setConnection('connected');
    const connection = ros.bridge.rosConnection!;
    const answer = connection.callOnConnection.bind(connection);
    connection.callOnConnection = (message: { op: string; id?: string; service?: string }) => {
        answer(message);
        if (message.op !== 'call_service' || message.service !== COMMAND_SERVICE) return;
        const values = { success: true, error: '', message: '', status_json: JSON.stringify({ phase: 'detect' }) };
        queueMicrotask(() => connection.emit(message.id!, { result: true, values }));
    };
    const session = await renderHook(() => useCalibrationSession('so_arm101_urdf'), undefined);
    const reader = await renderHook(() => useCalibrationStatus(), undefined);

    await act(async () => {
        await session.result.current.send('start');
    });

    assert.equal(reader.result.current.status?.phase, 'detect');
    assert.equal(session.result.current.supported, true);
    await session.unmount();
    await reader.unmount();
    await ros.setConnection('disconnected');
});

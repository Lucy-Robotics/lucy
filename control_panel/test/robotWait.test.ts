import { renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { useRobotWait } from '../src/hooks/useRobotWait.ts';

const RUNNING = {
    isAskingLucyd: false, isConnected: true, needsConnect: false, noRobot: false, isSwitching: false, picked: '', switchTimedOut: false,
    status: null, robotName: 'Marty', hasConfig: true, isConfigLoading: false, configError: null,
};

test('the robot cannot be driven while lucyd has not told whether its stack is ready', async () => {
    const hook = await renderHook(useRobotWait, { ...RUNNING, isAskingLucyd: true });
    assert.equal(hook.result.current.reason, 'Connecting to Lucy');
    await hook.rerender(RUNNING);
    assert.equal(hook.result.current.reason, '');
    await hook.unmount();
});

test('the robot cannot be driven before its configuration is there', async () => {
    const hook = await renderHook(useRobotWait, { ...RUNNING, hasConfig: false });
    assert.equal(hook.result.current.reason, 'Loading the robot configuration');
    await hook.unmount();
});

test('a robot being stopped is not said to be starting', async () => {
    const status = { robot: 'marty_urdf', status: 'stopping' as const, ready: false, label: '' };
    const hook = await renderHook(useRobotWait, { ...RUNNING, status });
    assert.equal(hook.result.current.reason, 'Stopping Marty');
    await hook.unmount();
});

test('a switch that never finishes is reported, and an old timeout does not come back with the next drop', async () => {
    const hook = await renderHook(useRobotWait, { ...RUNNING, isSwitching: true, switchTimedOut: true });
    assert.equal(hook.result.current.reason, 'Marty is still not ready');
    assert.equal(hook.result.current.problem!.fix, 'dismiss');
    await hook.rerender({ ...RUNNING, isConnected: false, switchTimedOut: true });
    assert.equal(hook.result.current.problem, null);
    await hook.unmount();
});

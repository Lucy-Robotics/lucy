import './withoutMessageChannel.ts';
import { act, renderHook, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { forgetRobotModel, useRobotModel } from '../src/hooks/useRobotModel.ts';
import { describeRobot } from './describeRobot.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

// jsdom has no WebGL, and three-stdlib asks once whether a context exists: answer before the first test.
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });

test('a robot that is still starting is not reported as silent, a started one is after 20 s', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'setInterval'] });
    fakeRosConnection();
    const hook = await renderHook((isExpected: boolean) => useRobotModel(isExpected), false);
    await act(async () => t.mock.timers.tick(60_000));
    assert.equal(hook.result.current.error, null);

    await hook.rerender(true);
    await act(async () => t.mock.timers.tick(20_000));
    assert.match(hook.result.current.error!, /No URDF received/);
    await hook.unmount();
});

test('a model stops being the one of a robot that no longer describes itself', async () => {
    fakeRosConnection();
    const hook = await renderHook(() => useRobotModel(), undefined);
    assert.equal(hook.result.current.isDescribed, false);
    await describeRobot(ROBOT_URDF);
    assert.equal(hook.result.current.isDescribed, true);
    await describeRobot(null);
    assert.equal(hook.result.current.isDescribed, false);
    await hook.unmount();
});

test('a robot picked again after another one failed to start is loaded again', async () => {
    fakeRosConnection();
    const hook = await renderHook(() => useRobotModel(), undefined);
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => hook.result.current.robot !== null && !hook.result.current.loading));

    forgetRobotModel();
    await describeRobot(null);
    assert.equal(hook.result.current.loading, true);
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => !hook.result.current.loading), 'the loading bar ends');
    assert.ok(hook.result.current.robot);
    await hook.unmount();
});

test('a robot already loaded that stays silent after a reconnection is reported, until it describes itself', async (t) => {
    fakeRosConnection();
    const hook = await renderHook((isExpected: boolean) => useRobotModel(isExpected), true);
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => hook.result.current.robot !== null && !hook.result.current.loading));

    t.mock.timers.enable({ apis: ['setTimeout', 'setInterval'] });
    await describeRobot(null);
    await hook.rerender(false);
    await hook.rerender(true);
    await act(async () => t.mock.timers.tick(20_000));
    assert.match(hook.result.current.error ?? '', /No URDF received/);

    await describeRobot(ROBOT_URDF);
    assert.equal(hook.result.current.error, null);
    assert.ok(hook.result.current.robot);
    await hook.unmount();
});

test('during a switch the next model loads out of sight, and the old one is freed once it left the screen', async () => {
    let freed = 0;
    fakeRosConnection();
    const hook = await renderHook(({ isHeld }: { isHeld: boolean }) => useRobotModel(!isHeld, isHeld), { isHeld: false });
    await describeRobot(ROBOT_URDF);
    const old = hook.result.current.robot;
    assert.equal(old!.robotName, 'inmoov');
    old!.traverse((part) => (part as unknown as { geometry?: { addEventListener: (type: string, run: () => void) => void } }).geometry?.addEventListener('dispose', () => { freed++; }));
    await hook.rerender({ isHeld: true });
    await describeRobot(null);
    await describeRobot(ROBOT_URDF.replace('name="inmoov"', 'name="marty"'));
    assert.equal(hook.result.current.robot, old);
    assert.equal(freed, 0);
    await hook.rerender({ isHeld: false });
    assert.equal(hook.result.current.robot!.robotName, 'marty');
    assert.ok(freed > 0);
    assert.equal(hook.result.current.loading, false);
    await hook.unmount();
});

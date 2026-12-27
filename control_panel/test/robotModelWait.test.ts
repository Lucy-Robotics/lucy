import './withoutMessageChannel.ts';
import { act, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { useRobotModel } from '../src/hooks/useRobotModel.ts';
import { RobotDescriptionHandler } from '../src/Services/ros/handlers/RobotDescription.handler.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

const describe = (urdf: string | null) => act(async () => (
    RobotDescriptionHandler.getInstance() as unknown as { setUrdf: (urdf: string | null) => void }
).setUrdf(urdf));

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
    await describe(ROBOT_URDF);
    assert.equal(hook.result.current.isDescribed, true);
    await describe(null);
    assert.equal(hook.result.current.isDescribed, false);
    await hook.unmount();
});

import './withoutMessageChannel.ts';
import { act, render, wait, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG, ROBOT_URDF } from './fixtures/backendReplies.ts';
import { describeRobot } from './describeRobot.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import type { ActiveState, JobKind } from '../src/Services/lucyd/types.ts';
import { StopLucyButton } from '../src/Components/StopLucyButton.tsx';
import { RobotComponentStack } from '../src/Components/ControlPage/RobotComponentStack.tsx';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import { EMPTY_STATUS } from '../src/features/hardwareConfiguration/calibration/calibrationModel.ts';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';

// jsdom has no WebGL, and three-stdlib asks once whether a context exists: answer before the first test.
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });

let setPageOpen: (isOpen: boolean) => void;
const ControlRoute = () => {
    const [isOpen, setIsOpen] = React.useState(true);
    setPageOpen = setIsOpen;
    return isOpen ? React.createElement(RobotControlPanel) : null;
};

async function renderPage(backends = ['emulator', 'hardware', 'simulation'], running?: [unit: string, state: ActiveState, job?: JobKind], services: Record<string, unknown> = {}, prepare?: (lucyd: ReturnType<typeof fakeLucyd>) => void) {
    const ros = fakeRosConnection({ services });
    ros.bridge.connect = (async () => undefined) as typeof ros.bridge.connect;
    ros.bridge.disconnect = () => undefined;
    await ros.setConnection('disconnected');
    const lucyd = fakeLucyd(backends);
    prepare?.(lucyd);
    if (running) await lucyd.setUnit(...running);
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null,
            React.createElement(RobotInstancesProvider, null, React.createElement(StopLucyButton, { isConnected: false }), React.createElement(ControlRoute))))));
    const button = (label: string) => page.container.querySelector<HTMLButtonElement>(`[aria-label^="${label}: "]`);
    const pick = async (menu: string, choice: string) => {
        await waitFor(() => !!button(menu) && !button(menu)!.disabled);
        await act(async () => button(menu)!.click());
        const item = () => [...document.querySelectorAll<HTMLElement>('.ant-dropdown:not(.ant-dropdown-hidden) .ant-dropdown-menu-item')]
            .find((entry) => entry.textContent === choice);
        assert.ok(await waitFor(() => !!item()), `${choice} is in the ${menu} menu`);
        await act(async () => item()!.click());
    };
    const close = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        lucyd.restore();
        document.body.innerHTML = '';
    };
    const text = () => page.container.textContent!;
    const control = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Control Robot"]')!;
    const isWaitingForJoints = () => page.container.querySelector('.joint-skeleton') !== null;
    return { ros, lucyd, button, pick, close, text, control, isWaitingForJoints };
}

const isLoading = (menu: string) => document.querySelector(`[aria-label^="${menu}: "]`)!.parentElement!.querySelector('.switch-ring') !== null;
const viewSettings = () => document.querySelector('[aria-label="View settings"]');

test('with no robot running, the middle of the page asks for a robot and a backend, and starts once it has both', async () => {
    const { ros, lucyd, button, pick, close, text } = await renderPage();
    const isInMiddle = (label: string) => button(label)!.closest('.is-centered') !== null;
    assert.ok(await waitFor(() => !!button('Robot')));
    assert.doesNotMatch(text(), /Starting|Connecting/);
    assert.equal(button('Robot')!.textContent, 'Choose a robot');
    assert.equal(button('Backend')!.textContent, 'Choose a backend');
    assert.ok(isInMiddle('Robot') && isInMiddle('Backend'));

    await pick('Backend', 'Emulator');
    assert.deepEqual(lucyd.commands(), []);
    await pick('Robot', 'InMoov');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@inmoov_urdf']);
    assert.match(text(), /Starting InMoov/);
    assert.equal(viewSettings(), null, 'the view stays empty until there is a robot to draw');
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [true, true]);
    assert.ok(isInMiddle('Robot') && isInMiddle('Backend'), 'the menus are seen loading where they were clicked');
    assert.ok(await waitFor(() => !isInMiddle('Robot') && !isInMiddle('Backend')), 'then they stand in the toolbar');

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await ros.setConnection('connected');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => viewSettings() !== null && !isLoading('Robot') && !isLoading('Backend')));
    assert.equal(button('Robot')!.textContent, 'InMoov');
    assert.equal(button('Backend')!.textContent, 'Emulator');

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await ros.setConnection('disconnected');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'Choose a robot'), 'a stopped robot is not proposed again');
    assert.equal(button('Backend')!.textContent, 'Choose a backend');
    await close();
});

test('with no robot running, only the backgrounds of the joints and of the 3D view are left', async () => {
    const { ros, lucyd, button, close, text, isWaitingForJoints } = await renderPage();
    assert.ok(await waitFor(() => !!button('Robot')));
    assert.doesNotMatch(text(), /not ready/);
    assert.equal(viewSettings(), null);
    assert.equal(isWaitingForJoints(), false);
    assert.equal(document.querySelector('.joint-category-card')!.textContent, '');

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => /neck/.test(text())));
    assert.equal(viewSettings(), null, 'the joints are there, the model is not');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => viewSettings() !== null));
    await close();
});

test('with no robot running, picking a robot starts nothing until a backend is picked', async () => {
    const { lucyd, button, pick, close } = await renderPage();
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), []);
    assert.equal(button('Robot')!.textContent, 'Marty');
    await pick('Backend', 'Simulation');
    assert.deepEqual(lucyd.commands(), ['start lucy.simulation@marty_urdf']);
    await close();
});

test('the only backend installed is not asked for', async () => {
    const { lucyd, button, pick, close } = await renderPage(['emulator']);
    assert.ok(await waitFor(() => button('Backend')?.textContent === 'Emulator'));
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@marty_urdf']);
    await close();
});

test('a robot and a backend installed since the last visit carry a dot until they are used', async () => {
    localStorage.setItem('lucy_seen_modules', JSON.stringify(['lucy', 'control_panel', 'inmoov_urdf', 'emulator']));
    const { button, pick, close } = await renderPage(['emulator', 'simulation']);
    const dotted = () => [button('Robot')!, button('Backend')!].map((element) => element.parentElement!.querySelector('.new-dot') !== null);
    assert.ok(await waitFor(() => !!button('Robot') && dotted().every(Boolean)));

    await pick('Robot', 'Marty, new');
    assert.deepEqual(dotted(), [false, true]);
    await pick('Backend', 'Simulation, new');
    assert.deepEqual(dotted(), [false, false]);
    await close();
    localStorage.removeItem('lucy_seen_modules');
});

test('a robot and a backend started outside lucyd lose their dot too', async () => {
    localStorage.setItem('lucy_seen_modules', JSON.stringify(['lucy', 'control_panel', 'marty_urdf', 'simulation']));
    const { ros, button, close } = await renderPage(['emulator', 'simulation']);
    const dotted = () => [button('Robot')!, button('Backend')!].map((element) => element.parentElement!.querySelector('.new-dot') !== null);
    const wereNew = await waitFor(() => !!button('Robot') && dotted().every(Boolean));
    await ros.setConnection('connected');
    await ros.receive('/lucy/robots', { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf'], names: { inmoov_urdf: 'InMoov', marty_urdf: 'Marty' } });
    await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running', backend: 'emulator', backends: ['emulator'] });
    const isRunning = await waitFor(() => button('Robot')?.textContent === 'InMoov' && button('Backend')?.textContent === 'Emulator');
    const areUsed = await waitFor(() => !dotted().some(Boolean));
    await close();
    localStorage.removeItem('lucy_seen_modules');
    assert.deepEqual([wereNew, isRunning, areUsed], [true, true, true]);
});

test('the older list of the launcher forgets no module seen while lucyd has not answered', async () => {
    const seen = JSON.stringify(['core', 'inmoov_urdf', 'marty_urdf']);
    localStorage.setItem('lucy_seen_modules', seen);
    const { ros, close } = await renderPage(undefined, undefined, {}, (lucyd) => lucyd.keepSilent());
    await ros.setConnection('connected');
    await ros.receive('/lucy/modules', { modules: [], installed: ['core', 'inmoov_urdf'] });
    const kept = localStorage.getItem('lucy_seen_modules');
    await close();
    localStorage.removeItem('lucy_seen_modules');
    assert.equal(kept, seen);
});

async function renderRunningInMoov(services?: Record<string, unknown>) {
    const rig = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active'], services);
    await rig.ros.setConnection('connected');
    assert.ok(await waitFor(() => rig.button('Robot')?.textContent === 'InMoov'));
    return rig;
}

test('switching robot stops the running one, and starts the new one once it is down, across the disconnection', async () => {
    const { ros, lucyd, button, pick, close, text } = await renderRunningInMoov();
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf']);

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'deactivating', 'stop');
    await ros.setConnection('disconnected');
    assert.equal(lucyd.commands().length, 1);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands().slice(1), ['start lucy.emulator@marty_urdf']);
    assert.match(text(), /Starting Marty/);

    await lucyd.setUnit('lucy.emulator@marty_urdf', 'active');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'Marty'));
    await close();
});

test('a robot the backend does not run starts on the default backend, and the page says so', async () => {
    const { ros, lucyd, button, pick, close } = await renderPage(undefined, undefined, {}, (fake) => fake.refuseRobot('lucy.simulation@', 'marty_urdf'));
    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'active');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Backend')?.textContent === 'Simulation'));
    await pick('Robot', 'Marty');
    assert.ok(await waitFor(() => /Marty does not run on Simulation: now on Emulator/.test(document.body.textContent!)));
    assert.deepEqual(lucyd.commands(), ['stop lucy.simulation@inmoov_urdf']);
    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'inactive');
    assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.emulator@marty_urdf'));

    await close();
});

test('a backend that does not run the robot is greyed out, with the reason', async () => {
    const { ros, lucyd, button, close } = await renderPage(undefined, undefined, {}, (fake) => fake.refuseRobot('lucy.simulation@', 'marty_urdf'));
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'active');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'Marty' && !button('Backend')!.disabled));
    await act(async () => button('Backend')!.click());
    const simulation = () => [...document.querySelectorAll('.ant-dropdown-menu-item')].find((entry) => entry.textContent === 'Simulation');
    assert.ok(await waitFor(() => !!simulation()));
    assert.equal(simulation()!.getAttribute('aria-disabled'), 'true');
    assert.equal(simulation()!.getAttribute('title'), 'Marty does not run on Simulation');
    await close();
});

test('switching backend keeps the robot', async () => {
    const { lucyd, pick, close } = await renderRunningInMoov();
    await pick('Backend', 'Simulation');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf', 'start lucy.simulation@inmoov_urdf']);
    await close();
});

test('a backend then a robot picked at once start together, once the running robot is down', async () => {
    const { lucyd, button, pick, close } = await renderRunningInMoov();
    await pick('Backend', 'Simulation');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'deactivating', 'stop');
    await pick('Robot', 'Marty');
    assert.deepEqual([button('Backend')!.textContent, button('Robot')!.textContent], ['Simulation', 'Marty']);
    assert.ok(lucyd.commands().every((command) => command === 'stop lucy.emulator@inmoov_urdf'));
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands().filter((command) => command.startsWith('start')), ['start lucy.simulation@marty_urdf']);
    await close();
});

test('a robot picked right after another was started stops that one first', async () => {
    const { ros, lucyd, button, pick, close } = await renderRunningInMoov();
    await pick('Backend', 'Simulation');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.equal(lucyd.commands().at(-1), 'start lucy.simulation@inmoov_urdf');
    await lucyd.setUnit('core.rsp@inmoov_urdf', 'activating', 'start');
    await pick('Robot', 'Marty');
    assert.equal(lucyd.commands().at(-1), 'stop lucy.simulation@inmoov_urdf', 'what it started still runs');
    await lucyd.setUnit('core.rsp@inmoov_urdf', 'inactive');
    assert.equal(lucyd.commands().at(-1), 'start lucy.simulation@marty_urdf');
    await lucyd.setUnit('lucy.simulation@marty_urdf', 'active');
    await ros.setConnection('connected');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => !isLoading('Robot')));
    assert.deepEqual([button('Backend')!.textContent, button('Robot')!.textContent], ['Simulation', 'Marty']);
    await close();
});

test('picking the first robot again while it stops brings it back', async () => {
    const { lucyd, pick, close } = await renderRunningInMoov();
    await pick('Robot', 'Marty');
    await pick('Robot', 'InMoov');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands().filter((command) => command.startsWith('start')), ['start lucy.emulator@inmoov_urdf']);
    await close();
});

test('a robot another client is starting gives way to the one picked', async () => {
    const { lucyd, pick, close } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'activating', 'start']);
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf']);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.equal(lucyd.commands().at(-1), 'start lucy.emulator@marty_urdf');
    await close();
});

for (const [name, state] of [['running', 'active'], ['failed', 'failed']] as const) {
    test(`leaving a ${name} robot waits for every unit it started, so the next one reads its own description`, async () => {
        const { lucyd, pick, close } = await renderRunningInMoov();
        await lucyd.setUnit('core.rsp@inmoov_urdf', 'active');
        await lucyd.setUnit('lucy.emulator@inmoov_urdf', state);
        await pick('Backend', 'Simulation');
        await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
        assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf']);
        await lucyd.setUnit('core.rsp@inmoov_urdf', 'inactive');
        assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.simulation@inmoov_urdf'));
        await close();
    });
}

test('the menus are locked while another client controls the robot', async () => {
    const { ros, button, close } = await renderRunningInMoov();
    await ros.receive('/lucy/active_client', 'another-panel');
    assert.equal(button('Robot')!.disabled, true);
    assert.equal(button('Backend')!.disabled, true);
    await ros.receive('/lucy/active_client', '');
    await close();
});

test('the menus are locked while the connection to a running robot is lost, as nobody knows who controls it', async () => {
    const { ros, button, close, text } = await renderRunningInMoov();
    await ros.receive('/lucy/active_client', 'another-panel');
    await ros.setConnection('disconnected');
    assert.match(text(), /Connecting to Lucy/);
    const locked = [button('Robot')!.disabled, button('Backend')!.disabled];
    await close();
    assert.deepEqual(locked, [true, true]);
});

const drivenBy = (plugin: string) => ROBOT_URDF.replace('</robot>', `<ros2_control><hardware><plugin>${plugin}</plugin></hardware></ros2_control></robot>`);
const EMULATED = drivenBy('lucy_emulator_control/EmulatorSystem');
const REAL = drivenBy('lucy_ros2_control_hardware/LucySystemHardware');

for (const [answer, backend, urdf, robot] of [
    ['a real robot instead of the emulated one', 'emulator', REAL, 'inmoov_urdf'],
    ['an emulated robot instead of the real one', 'hardware', EMULATED, 'inmoov_urdf'],
    ['another robot', 'emulator', EMULATED, 'marty_urdf'],
]) {
    test(`the page neither takes nor keeps control when lucy_api answers for ${answer}`, async () => {
        const { ros, control, close, text } = await renderPage(undefined, [`lucy.${backend}@inmoov_urdf`, 'active'], { '/config/get': { ...HARDWARE_CONFIG(), robot_package: robot } });
        await ros.setConnection('connected');
        await describeRobot(urdf);
        assert.ok(await waitFor(() => /Not your robot/.test(text())));
        assert.ok(control().disabled);

        await ros.receive('/lucy/active_client', ControlModeHandler.getInstance().clientId);
        assert.equal(control().getAttribute('aria-pressed'), 'false');
        assert.deepEqual(ros.serviceCalls('/lucy/control').map((call) => call!.acquire), [false]);
        await describeRobot(null);
        await close();
    });
}

test('a robot whose port another Lucy answers on can be started again, even while a client of that one controls it', async () => {
    const { ros, lucyd, button, close, text } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active']);
    await ros.setConnection('connected');
    await describeRobot(REAL);
    assert.ok(await waitFor(() => /Not your robot/.test(text())));
    await ros.receive('/lucy/active_client', 'client-of-the-other-lucy');
    const areMenusLocked = button('Robot')!.disabled || button('Backend')!.disabled;
    const restart = () => [...document.querySelectorAll('button')].find((entry) => entry.textContent === 'Restart');
    await act(async () => restart()?.click());
    const isStillOffered = restart() !== undefined;
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await waitFor(() => lucyd.commands().length === 2);
    const commands = lucyd.commands();
    await ros.receive('/lucy/active_client', '');
    await describeRobot(null);
    await close();
    assert.deepEqual({ areMenusLocked, isStillOffered, commands }, {
        areMenusLocked: false, isStillOffered: false, commands: ['stop lucy.emulator@inmoov_urdf', 'start lucy.emulator@inmoov_urdf'],
    });
});

test('with two robots running, the one of the selected instance is compared with the robot that answers', async () => {
    const { ros, lucyd, button, control, close, text } = await renderPage(undefined, ['lucy.simulation@inmoov_urdf', 'active']);
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'active');
    await act(() => wait(300));
    await ros.setConnection('connected');
    await describeRobot(REAL);
    const isSeen = await waitFor(() => /Not your robot/.test(text()));
    const isLocked = control().disabled;
    const robot = button('Robot')!.textContent;
    await describeRobot(null);
    await close();
    assert.deepEqual({ isSeen, isLocked, robot }, { isSeen: true, isLocked: true, robot: 'InMoov' });
});

test('a robot that failed is said to have failed while its API is still up', async () => {
    const { ros, control, close, text } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'failed']);
    await ros.setConnection('connected');
    const isSaid = await waitFor(() => /Lucy is not ready \(lucy\.emulator@inmoov_urdf\)/.test(text()));
    const isLocked = control().disabled;
    await close();
    assert.deepEqual({ isSaid, isLocked }, { isSaid: true, isLocked: true });
});

test('a robot that failed is still the one shown, and not controlled, while another robot runs', async () => {
    const { ros, lucyd, button, control, close, text } = await renderPage(undefined, ['lucy.hardware@inmoov_urdf', 'failed']);
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'active');
    await act(() => wait(300));
    await ros.setConnection('connected');
    await describeRobot(REAL);
    const isSaid = await waitFor(() => /Lucy is not ready \(lucy\.hardware@inmoov_urdf\)/.test(text()));
    const isLocked = control().disabled;
    const robot = button('Robot')!.textContent;
    await describeRobot(null);
    await close();
    assert.deepEqual({ isSaid, isLocked, robot }, { isSaid: true, isLocked: true, robot: 'InMoov' });
});

test('control cannot be taken until the robot that answers is known to be the one lucyd runs', async () => {
    const { ros, control, close } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active']);
    await ros.setConnection('connected');
    const isOpenedTooEarly = await waitFor(() => !control().disabled, 1000);
    await describeRobot(EMULATED);
    const isOpenedOnceKnown = await waitFor(() => !control().disabled);
    await describeRobot(null);
    await close();
    assert.deepEqual({ isOpenedTooEarly, isOpenedOnceKnown }, { isOpenedTooEarly: false, isOpenedOnceKnown: true });
});

test('without lucyd, control can still be taken on the robot it confirmed, not on one connected afterwards', async () => {
    const { ros, lucyd, control, close } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active']);
    await ros.setConnection('connected');
    await describeRobot(EMULATED);
    const isOpen = await waitFor(() => !control().disabled);
    lucyd.refuse('hello', 'gone');
    await lucyd.shutDown();
    const isOpenWithoutLucyd = !control().disabled;
    await ros.setConnection('disconnected');
    await describeRobot(null);
    await ros.setConnection('connected');
    await describeRobot(EMULATED);
    const isOpenAfterReconnection = await waitFor(() => !control().disabled, 1000);
    await describeRobot(null);
    await close();
    assert.deepEqual({ isOpen, isOpenWithoutLucyd, isOpenAfterReconnection }, { isOpen: true, isOpenWithoutLucyd: true, isOpenAfterReconnection: false });
});

for (const [whose, urdf, isOurs] of [['confirmed', EMULATED, true], ['known as not yours', REAL, false]] as const) {
    test(`without lucyd, a robot ${whose} still is after another page was opened`, async () => {
        const { ros, lucyd, control, close, text } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active']);
        const shown = () => ({ isOpen: !control().disabled, isRefused: /Not your robot/.test(text()) });
        await ros.setConnection('connected');
        await describeRobot(urdf);
        await waitFor(() => shown().isOpen || shown().isRefused);
        lucyd.refuse('hello', 'gone');
        await lucyd.shutDown();
        const before = shown();
        await act(async () => setPageOpen(false));
        await act(async () => setPageOpen(true));
        await waitFor(() => shown().isOpen || shown().isRefused, 1000);
        const after = shown();
        await describeRobot(null);
        await close();
        const expected = { isOpen: isOurs, isRefused: !isOurs };
        assert.deepEqual({ before, after }, { before: expected, after: expected });
    });
}

for (const [dialog, answer, isOurs] of [
    ['to take control from another client', 'Take Control Anyway', false],
    ['to retake control', 'Retake Control', true],
] as const) {
    test(`the question ${dialog} goes away when the robot that answers is not yours any more`, async () => {
        const { ros, control, close } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'active']);
        const button = () => [...document.querySelectorAll('button')].find(({ textContent }) => textContent === answer);
        await ros.setConnection('connected');
        await describeRobot(EMULATED);
        await waitFor(() => !control().disabled);
        if (isOurs) await ros.receive('/lucy/active_client', ControlModeHandler.getInstance().clientId);
        await ros.receive('/lucy/active_client', 'another-panel');
        if (!isOurs) await act(async () => control().click());
        const isAsked = await waitFor(() => !!button());
        await describeRobot(REAL);
        const isStillAsked = !!button();
        await ros.receive('/lucy/active_client', '');
        await describeRobot(null);
        await close();
        assert.deepEqual({ isAsked, isStillAsked }, { isAsked: true, isStillAsked: false });
    });
}

for (const [robot, isShown] of [['inmoov_urdf', true], ['marty_urdf', false]] as const) {
    test(`the calibration badge is ${isShown ? 'shown for the robot lucyd runs' : 'hidden when lucy_api answers for another real robot'}`, async () => {
        const { ros, close } = await renderPage(undefined, ['lucy.hardware@inmoov_urdf', 'active'], { '/config/get': { ...HARDWARE_CONFIG(), robot_package: robot } });
        await ros.setConnection('connected');
        await describeRobot(REAL);
        await ros.receive('/lucy/calibration/status', { ...EMPTY_STATUS, identity: { state: 'offsets_differ', message: '' } });
        const isBadgeShown = await waitFor(() => !!document.querySelector('[data-testid="follower-calibration-badge"]'));
        await describeRobot(null);
        await close();
        assert.equal(isBadgeShown, isShown);
    });
}

for (const [backend, urdf] of [['emulator', EMULATED], ['hardware', REAL]]) {
    test(`the robot lucyd runs on ${backend} can be controlled`, async () => {
        const { ros, control, close } = await renderPage(undefined, [`lucy.${backend}@inmoov_urdf`, 'active']);
        await ros.setConnection('connected');
        await describeRobot(urdf);
        assert.ok(await waitFor(() => !control().disabled));
        await ros.receive('/lucy/active_client', ControlModeHandler.getInstance().clientId);
        assert.equal(control().getAttribute('aria-pressed'), 'true');
        assert.deepEqual(ros.serviceCalls('/lucy/control'), []);
        await ros.receive('/lucy/active_client', '');
        await describeRobot(null);
        await close();
    });
}

test('at first start the parts appear one by one, and take control comes last', async () => {
    const { ros, lucyd, button, close, text, control, isWaitingForJoints } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'activating', 'start']);
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'InMoov'));
    assert.equal(button('Robot')!.disabled, false, 'another robot can be picked instead');
    assert.ok(isWaitingForJoints());
    assert.ok(control().disabled);

    await ros.setConnection('connected');
    assert.ok(await waitFor(() => /neck/.test(text())));
    assert.ok(!isWaitingForJoints());
    assert.ok(document.querySelector('.joint-values-pending'), 'a value nobody measured yet is not shown');
    assert.ok(control().disabled, 'the joints are there, the stack is not ready');

    await ros.receiveMessage('/joint_states', { name: ['neck_joint'], position: [0.5] });
    assert.ok(await waitFor(() => !document.querySelector('.joint-values-pending')));
    assert.ok(control().disabled);

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await describeRobot(EMULATED);
    assert.ok(await waitFor(() => !control().disabled));
    assert.equal(button('Robot')!.disabled, false);
    assert.doesNotMatch(text(), /Starting/);
    await describeRobot(null);
    await close();
});

test('both menus load while another client, such as the TUI, starts the robot, and neither does while it stops', async () => {
    const { ros, lucyd, button, close, text } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'activating', 'start']);
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'InMoov'));
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [true, true]);

    await ros.setConnection('connected');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    assert.ok(await waitFor(() => !isLoading('Robot') && !isLoading('Backend')));

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'deactivating', 'stop');
    assert.match(text(), /Stopping InMoov/);
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [false, false]);
    await close();
});

test('a simulation that hangs says so, and one that restarts loads until it answers', async () => {
    const { ros, lucyd, close, text, control } = await renderRunningInMoov();
    await describeRobot(ROBOT_URDF.replace('</robot>', '<lucy_capabilities simulated="true"/></robot>'));
    await lucyd.setUnit('emulator.sim@inmoov_urdf', 'active');
    assert.ok(await waitFor(() => !control().disabled));

    await ros.receive('/lucy/control_blocked', 'the simulation is not answering');
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [false, false]);
    assert.ok(control().disabled);
    assert.match(text(), /The simulation is not answering/);
    assert.doesNotMatch(text(), /Starting/);

    await lucyd.setUnit('emulator.sim@inmoov_urdf', 'activating');
    assert.ok(await waitFor(() => isLoading('Robot') && isLoading('Backend')));
    assert.ok(control().disabled);
    assert.match(text(), /Starting InMoov/);
    assert.doesNotMatch(text(), /not answering/);

    await lucyd.setUnit('emulator.sim@inmoov_urdf', 'active');
    await ros.receive('/lucy/control_blocked', '');
    assert.ok(await waitFor(() => !control().disabled && !isLoading('Robot') && !isLoading('Backend')));
    await close();
});

test('a simulation that never answers ends its loader in the failed start, said once', async () => {
    const { ros, lucyd, pick, close, text } = await renderRunningInMoov();
    await pick('Backend', 'Simulation');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.simulation@inmoov_urdf'));
    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'activating', 'start');
    await describeRobot(ROBOT_URDF.replace('</robot>', '<lucy_capabilities simulated="true"/></robot>'));
    await ros.receive('/lucy/control_blocked', 'the simulation is not answering');
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [true, true]);

    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => /InMoov did not start/.test(text()) && !isLoading('Robot') && !isLoading('Backend')));
    assert.doesNotMatch(text(), /not answering|Starting/);
    await ros.receive('/lucy/control_blocked', '');
    await close();
});

test('a real arm that does not answer keeps its message and no loader', async () => {
    const { ros, close, text, control } = await renderPage(undefined, ['lucy.hardware@inmoov_urdf', 'active']);
    await ros.setConnection('connected');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => !control().disabled));
    await ros.receive('/lucy/control_blocked', 'the arm is not answering, check its USB cable');
    assert.ok(control().disabled);
    assert.match(text(), /The arm is not answering, check its USB cable/);
    assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [false, false]);
    await ros.receive('/lucy/control_blocked', '');
    await close();
});

test('a dropped connection takes the values and take control away until it is back', async () => {
    const { ros, close, text, control, isWaitingForJoints } = await renderRunningInMoov();
    await describeRobot(EMULATED);
    assert.ok(await waitFor(() => !control().disabled));
    await ros.setConnection('disconnected');
    assert.ok(control().disabled);
    assert.ok(isWaitingForJoints());
    assert.match(text(), /Connecting to Lucy/);

    await ros.setConnection('connected');
    await describeRobot(EMULATED);
    assert.ok(await waitFor(() => !control().disabled && !isWaitingForJoints()));
    await close();
});

test('with auto-connect off, a dropped connection is not said to be coming back, and can be made again', async () => {
    const { ros, close, text } = await renderRunningInMoov();
    const dialled: string[] = [];
    ros.bridge.connect = (async (url: string) => { dialled.push(url); }) as typeof ros.bridge.connect;
    const setAutoConnect = (isOn: boolean) => act(async () => {
        localStorage.setItem('autoConnectEnabled', String(isOn));
        window.dispatchEvent(new window.Event('autoConnectChanged'));
    });
    const connectButton = () => [...document.querySelectorAll('button')].find((entry) => entry.textContent === 'Connect');

    await setAutoConnect(false);
    await ros.setConnection('disconnected');
    assert.doesNotMatch(text(), /Connecting to Lucy/);
    assert.ok(connectButton());
    await act(async () => connectButton()!.click());
    assert.deepEqual(dialled, [ros.bridge.currentUrl]);
    await ros.setConnection('connecting');
    assert.match(text(), /Connecting to Lucy/);

    await ros.setConnection('disconnected');
    await setAutoConnect(true);
    assert.match(text(), /Connecting to Lucy/, 'the header dials again by itself');
    assert.equal(connectButton(), undefined);
    localStorage.removeItem('autoConnectEnabled');
    await close();
});

test('switching backend changes nothing but the two menus, both loading until the new stack is ready', async () => {
    const { ros, lucyd, button, pick, close, text, control, isWaitingForJoints } = await renderRunningInMoov();
    await describeRobot(EMULATED);
    assert.ok(await waitFor(() => !control().disabled));
    const seen: string[] = [];
    const page = document.querySelector('.viewer-toolbar')!.parentElement!;
    const record = new MutationObserver(() => {
        const found = document.querySelector('.joint-skeleton, .wait-notice, .menu-placeholder, .lucy-loader');
        if (found) seen.push(found.className);
        if (!page.isConnected) seen.push('page remounted');
    });
    await pick('Backend', 'Simulation');
    record.observe(document.body, { subtree: true, childList: true, attributes: true });
    const assertUnchanged = (when: string) => {
        assert.deepEqual([isLoading('Robot'), isLoading('Backend')], [true, true], when);
        assert.equal(button('Backend')!.textContent, 'Simulation', when);
        assert.equal(button('Robot')!.textContent, 'InMoov', when);
        assert.match(text(), /neck/, when);
        assert.ok(control().disabled, when);
    };
    assertUnchanged('after the click');
    await ros.setConnection('disconnected');
    assertUnchanged('while the bridge is down');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'activating', 'start');
    assertUnchanged('while the new stack starts');
    await lucyd.setUnit('lucy.simulation@inmoov_urdf', 'active');
    assertUnchanged('while the stack is up but not its bridge');
    await ros.setConnection('connected');
    assertUnchanged('while the 3D model is not there');
    await describeRobot(drivenBy('gz_ros2_control/GazeboSimSystem'));
    assert.ok(await waitFor(() => !document.querySelector('.switch-ring') && !control().disabled));
    record.disconnect();
    assert.deepEqual(seen, []);
    assert.equal(isWaitingForJoints(), false);
    await close();
});

test('a robot picked while the configuration of the running one still loads is shown starting', async () => {
    const { ros, lucyd, button, pick, close, text } = await renderRunningInMoov({ '/config/get': undefined });
    assert.match(text(), /Loading the robot configuration/);
    await pick('Robot', 'Marty');
    const notice = () => document.querySelector('.wait-notice')?.textContent ?? '';
    const seen = [notice()];
    await ros.setConnection('disconnected');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    seen.push(notice());
    const picked = [button('Robot')!.textContent, isLoading('Robot')];
    await close();
    for (const shown of seen) assert.match(shown, /Starting Marty/);
    assert.deepEqual(picked, ['Marty', true]);
});

test('a robot picked while another one starts takes the joints of that one away', async () => {
    const { ros, lucyd, pick, close, text, isWaitingForJoints } = await renderPage(undefined, ['lucy.emulator@inmoov_urdf', 'activating', 'start']);
    await pick('Robot', 'Marty');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => /neck/.test(text()) && !isWaitingForJoints()));
    await pick('Robot', 'InMoov');
    const seen = [/Starting InMoov/.test(text()), isWaitingForJoints()];
    await close();
    assert.deepEqual(seen, [true, true]);
});

test('the page does not name a robot before lucyd told which one runs', async () => {
    const seen = new Set<string>();
    const record = new MutationObserver(() => {
        for (const menu of document.querySelectorAll('[aria-label^="Robot: "]')) seen.add(menu.textContent!);
    });
    record.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true });
    const { button, close } = await renderPage(undefined, ['lucy.emulator@marty_urdf', 'active']);
    assert.ok(await waitFor(() => !!button('Robot')));
    record.disconnect();
    assert.deepEqual([...seen], ['Marty']);
    await close();
});

const dismiss = () => act(async () => document.querySelector<HTMLButtonElement>('[role="alert"] [aria-label="Dismiss"]')!.click());

test('a start lucyd refuses is reported beside the menus, until it is dismissed', async () => {
    const { lucyd, button, pick, close, text } = await renderPage();
    lucyd.refuse('start', 'no such device');
    await pick('Backend', 'Emulator');
    await pick('Robot', 'Marty');
    assert.ok(await waitFor(() => /Marty did not start: no such device/.test(text())));
    assert.equal(document.querySelector('.switch-ring'), null, 'the ring stops with the start');
    assert.equal(button('Robot')!.textContent, 'Choose a robot');
    assert.equal(button('Backend')!.textContent, 'Emulator');
    await dismiss();
    assert.doesNotMatch(text(), /did not start/);
    await close();
});

test('a real robot that does not start gives way to the simulated one, with its fix beside the menus', async () => {
    const { ros, lucyd, button, pick, close, text } = await renderRunningInMoov();
    lucyd.printed('hardware.usb_access@inmoov_urdf', ['lucyd: starting usb', 'Older run', 'lucyd: exited with code 1', 'lucyd: starting usb', 'USB blocked', '$ lucy allow-usb', 'lucyd: exited with code 1']);
    lucyd.printed('hardware.calibrated@inmoov_urdf', ['lucyd: starting calibrated', 'Older calibration'], 'dependency hardware.usb_access@inmoov_urdf failed');
    await pick('Backend', 'Hardware');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.setUnit('hardware.calibrated@inmoov_urdf', 'failed');
    await lucyd.setUnit('hardware.usb_access@inmoov_urdf', 'failed');
    await lucyd.setUnit('lucy.hardware@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.emulator@inmoov_urdf'));
    assert.equal(lucyd.commands().at(-2), 'stop lucy.hardware@inmoov_urdf', 'nothing of the real robot is left running');
    assert.equal(document.querySelectorAll('[role="alert"]').length, 1, 'one notice says it');

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await ros.setConnection('disconnected');
    await ros.setConnection('connected');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => button('Backend')?.textContent === 'Emulator' && !button('Backend')!.disabled));
    assert.match(text(), /USB blockedlucy allow-usb/);
    assert.doesNotMatch(text(), /lucyd: |Older/);

    await pick('Backend', 'Hardware');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.doesNotMatch(text(), /USB blocked/);
    assert.equal(lucyd.commands().at(-1), 'start lucy.hardware@inmoov_urdf');

    await lucyd.setUnit('hardware.usb_access@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.emulator@inmoov_urdf'), 'failing again the same way is seen too');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    assert.ok(await waitFor(() => /USB blocked/.test(text())));
    await close();
});

test('a simulated robot that fails in turn does not hide why the real one did', async () => {
    const { lucyd, button, pick, close, text } = await renderRunningInMoov();
    lucyd.printed('hardware.usb_access@inmoov_urdf', ['lucyd: starting usb', 'USB blocked', 'lucyd: exited with code 1']);
    lucyd.printed('emulator.control@inmoov_urdf', ['lucyd: starting control', 'Emulator broken', 'lucyd: exited with code 1']);
    await pick('Backend', 'Hardware');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.setUnit('hardware.usb_access@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => lucyd.commands().at(-1) === 'start lucy.emulator@inmoov_urdf'));
    await lucyd.setUnit('emulator.control@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => document.querySelector('.switch-ring') === null && !button('Backend')!.disabled));
    assert.match(text(), /InMoov did not start: USB blocked/);
    await pick('Backend', 'Emulator');
    await pick('Robot', 'InMoov');
    await lucyd.setUnit('emulator.control@inmoov_urdf', 'activating', 'start');
    await lucyd.setUnit('emulator.control@inmoov_urdf', 'failed');
    assert.ok(await waitFor(() => /InMoov did not start: Emulator broken/.test(text())), 'started by hand, it says its own');
    await close();
});

for (const [why, isLogRefused] of [['printed nothing', false], ['has a log this page may not read', true]] as const) {
    test(`a failed unit that ${why} is named`, async () => {
        const { lucyd, pick, close, text } = await renderPage();
        if (isLogRefused) lucyd.refuse('get', '`get` is not allowed on this transport');
        await pick('Backend', 'Emulator');
        await pick('Robot', 'Marty');
        await lucyd.setUnit('emulator.control@marty_urdf', 'failed');
        await lucyd.setUnit('lucy.emulator@marty_urdf', 'failed');
        assert.ok(await waitFor(() => /Marty did not start/.test(text())));
        const shown = text();
        await close();
        assert.match(shown, /Marty did not start: emulator\.control@marty_urdf/);
    });
}

async function renderFailedMartyWithItsApiUp() {
    const rig = await renderPage();
    await rig.pick('Backend', 'Emulator');
    await rig.pick('Robot', 'Marty');
    await rig.lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    await rig.ros.setConnection('connected');
    await rig.lucyd.setUnit('lucy.emulator@marty_urdf', 'failed');
    assert.ok(await waitFor(() => /Marty did not start/.test(rig.text())));
    await dismiss();
    return rig;
}

test('a robot whose start failed can be started again while its API is still up', async () => {
    const { lucyd, pick, close } = await renderFailedMartyWithItsApiUp();
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@marty_urdf', 'stop lucy.emulator@marty_urdf', 'start lucy.emulator@marty_urdf']);
    await close();
});

test('a robot whose start failed starts on another backend while its API is still up', async () => {
    const { lucyd, button, pick, close } = await renderFailedMartyWithItsApiUp();
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'Marty'));
    await pick('Backend', 'Simulation');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@marty_urdf', 'stop lucy.emulator@marty_urdf', 'start lucy.simulation@marty_urdf']);
    await close();
});

test('a robot picked while the API of a failed one is still up is the one that starts', async () => {
    const { ros, lucyd, button, pick, close } = await renderPage(undefined, ['lucy.emulator@marty_urdf', 'failed']);
    await ros.setConnection('connected');
    await pick('Robot', 'InMoov');
    assert.equal(button('Robot')!.textContent, 'InMoov');
    await pick('Backend', 'Simulation');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@marty_urdf', 'start lucy.simulation@inmoov_urdf']);
    await close();
});

const row = (backend: string) => document.querySelector(`[data-backend="${backend}"]`);

test('with no robot running, the installed backends and addons can be managed', async () => {
    const { pick, close } = await renderPage(['emulator', 'simulation']);
    await pick('Backend', 'Manage backends…');
    assert.ok(await waitFor(() => row('gazebo')?.textContent === 'GazeboReady'));
    assert.equal(row('emulator')!.textContent, 'EmulatorReady');
    assert.equal(row('hardware')!.textContent, 'HardwareInstall');
    assert.equal(row('simulation'), null);
    assert.ok(document.querySelector('[aria-label="Manage addons"]'));
    await close();
});

test('neither the backend Lucy runs on nor the one without physics can be removed', async () => {
    const { ros, button, pick, close } = await renderPage(undefined, ['lucy.simulation@inmoov_urdf', 'active'], {}, (fake) => fake.tag('lucy.emulator@', ['robot', 'simulation', 'no-physics']));
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'InMoov'));
    await pick('Robot', 'Manage robots…');
    assert.ok(await waitFor(() => row('gazebo')?.textContent === 'GazeboRunning'));
    assert.equal(row('emulator')!.textContent, 'Emulator (no physics)Ready');
    assert.deepEqual([...document.querySelectorAll('[data-backend] [aria-label^="Remove "]')].map((bin) => bin.getAttribute('aria-label')), ['Remove Hardware']);
    await close();
});

test('only the Install button of the backend menu installs, then the window offers to start the backend', async (t) => {
    const size = { download: 0, disk: 77_000_000, tools: 0, shared: 0, shared_with: [] };
    let missing = ['gazebo'];
    t.mock.method(globalThis, 'fetch', async () => Response.json({ gazebo: { ...size, robots: { inmoov_urdf: { ...size, missing } } } }));
    const { ros, lucyd, button, close } = await renderPage(['emulator', 'simulation']);
    await lucyd.setAvailable('lucy.simulation@', false);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await ros.setConnection('connected');
    const install = () => document.querySelector<HTMLElement>('.install-label');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'InMoov' && !button('Backend')!.disabled));
    await act(async () => button('Backend')!.click());
    assert.ok(await waitFor(() => install()?.textContent === 'Gazebo77 MBInstall'));
    await act(async () => install()!.click());
    assert.deepEqual(lucyd.commands(), []);

    missing = [];
    await act(async () => install()!.querySelector('button')!.click());
    assert.deepEqual(lucyd.commands(), ['start lucy.change@gazebo']);
    const start = () => [...document.querySelectorAll('button')].find((entry) => entry.textContent === 'Start Gazebo');
    await lucyd.setAvailable('lucy.simulation@', true);
    assert.ok(await waitFor(() => !!start()));
    assert.deepEqual(lucyd.commands(), ['start lucy.change@gazebo']);
    await act(async () => start()!.click());
    assert.equal(lucyd.commands().at(-1), 'stop lucy.emulator@inmoov_urdf');
    assert.equal(row('gazebo'), null);
    await close();
});

test('the Android app, where modules cannot be added, offers none', async () => {
    const userAgent = navigator.userAgent;
    Object.defineProperty(navigator, 'userAgent', { value: `${userAgent} LucyAndroid`, configurable: true });
    const { button, close } = await renderPage(['emulator', 'simulation']);
    assert.ok(await waitFor(() => !!button('Backend') && !button('Backend')!.disabled));
    for (const menu of ['Robot', 'Backend']) await act(async () => button(menu)!.click());
    assert.ok(await waitFor(() => document.querySelectorAll('.ant-dropdown-menu-item').length >= 4));
    assert.doesNotMatch(document.body.textContent!, /Manage|Install/);
    assert.equal(document.querySelector('[aria-label="Manage addons"]'), null);
    await close();
    Object.defineProperty(navigator, 'userAgent', { value: userAgent, configurable: true });
});

test('Stop Lucy stops lucyd itself, so that nothing of Lucy is left open', async () => {
    const { lucyd, close } = await renderRunningInMoov();
    await act(async () => document.querySelector<HTMLButtonElement>('[aria-label="Stop Lucy"]')!.click());
    assert.equal(lucyd.isAskedToShutDown(), true);
    assert.deepEqual(lucyd.commands(), []);
    await close();
});

test('a robot started after Stop Lucy shows its progress, then its failure', async () => {
    const { ros, lucyd, pick, close, text } = await renderRunningInMoov();
    await act(async () => document.querySelector<HTMLButtonElement>('[aria-label="Stop Lucy"]')!.click());
    await ros.setConnection('disconnected');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    await lucyd.shutDown();
    await pick('Backend', 'Emulator');
    await pick('Robot', 'Marty');
    assert.match(text(), /Starting Marty/);
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'failed');
    assert.ok(await waitFor(() => /Marty did not start/.test(text())));
    await dismiss();
    await close();
});

test('a missing addon says to refresh the page once Lucy serves another one', async () => {
    const script = document.head.appendChild(document.createElement('script'));
    script.setAttribute('src', '/assets/index-1.js');
    let served = '<script src="/assets/index-1.js"></script>';
    const fetchBefore = globalThis.fetch;
    globalThis.fetch = (async () => new Response(served)) as typeof fetch;
    const lucyd = fakeLucyd(['emulator']);
    const stack = React.createElement(RobotComponentStack, { components: [{ type: 'unknown_drive', params: {} }], sliders: null, page: {} as never });
    const view = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, stack)));
    const text = () => view.container.textContent!;
    assert.ok(await waitFor(() => /unknown_drive is missing from this panel build/.test(text())));

    served = '<script src="/assets/index-2.js"></script>';
    await lucyd.shutDown();
    assert.ok(await waitFor(() => /missing from this page\. Refresh the page to load it\./.test(text())), 'once the panel is back');
    await view.unmount();
    script.remove();
    lucyd.restore();
    globalThis.fetch = fetchBefore;
});

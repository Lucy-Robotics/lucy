import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait, waitFor } from '@panel-test/react-harness.ts';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { describeRobot } from '@panel-test/describeRobot.ts';
import { after, beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { message } from 'antd';
import { MemoryRouter } from 'react-router-dom';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';
import { ControlModeHandler } from '@panel/Services/ros/handlers/ControlMode.handler.ts';
import { ARM_LIMITS, ARM_URDF } from './arm.ts';

const POSE: Record<string, number> = { Rotation: 0.2, Pitch: -0.3, Elbow: 0.4, Wrist_Pitch: 0.5, Wrist_Roll: 0.1, Jaw: 0.3 };
const LIMITS = { ...ARM_LIMITS, Jaw: { min: -0.17, max: 1.74 } };
const HARDWARE = `version: 1
robot_name: so_arm101
boards:
  arm:
    serial_id: ''
    board_class: bus_servo_only
    controller:
      name: arm_controller
      type: joint_trajectory_controller/JointTrajectoryController
actuators:
${Object.entries(LIMITS).map(([name, { min, max }], i) => `  - id: ${name}
    urdf_joint: ${name}
    board: arm
    virtual_pin: ${i}
    physical_pin: ${i + 1}
    servo_type: '300'
    offset: 3
    direction: 1
    scale: 1
    limit_min: ${3 + min}
    limit_max: ${3 + max}
    default: ${3 + POSE[name]}
    enabled: true`).join('\n')}
`;
const TOPIC = '/arm_controller/joint_trajectory';
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });

const LOCK = 'Keep the tool in place while you move the joints';
let previewed: Record<string, number> = {};
const ros = fakeRosConnection({
    hardwareYaml: HARDWARE,
    services: { '/lucy/plan_move': () => ({ success: true, message: '', joint_names: Object.keys(previewed), positions: Object.values(previewed), blocked_joint: '' }) },
});
await ros.setConnection('connected');
const socket: { onmessage: ((event: { data: string }) => void) | null } = { onmessage: null };
Object.assign(ros.bridge.rosConnection!, { socket });
await describeRobot(ARM_URDF);
const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
    React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));

const sentPoses = () => (ros.publishedMessages(TOPIC) as { joint_names: string[]; points: { positions: number[] }[] }[])
    .map(({ joint_names, points }) => Object.fromEntries(joint_names.map((name, i) => [name, points[0].positions[i]])) as Record<string, number>);
const giveControl = (to: string) => ros.receiveMessage('/lucy/active_client', { data: to });
const takeControl = () => giveControl(ControlModeHandler.getInstance().clientId);
const button = (label: string) => page.container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
const isLocked = () => button(LOCK)!.getAttribute('aria-pressed') === 'true';
const clickLock = () => act(async () => button(LOCK)!.click());
const input = (name: string) => [...page.container.querySelectorAll<HTMLElement>('.joint-control-card')]
    .find((card) => card.textContent!.includes(name))?.querySelector<HTMLInputElement>('.ant-input-number-input');
const type = (name: string, degrees: number) => act(async () => {
    const field = input(name)!;
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(field, String(degrees));
    field.dispatchEvent(new window.Event('input', { bubbles: true }));
});
const warnings: string[] = [];
message.warning = ((shown: { content: string } | string) => { warnings.push(typeof shown === 'string' ? shown : shown.content); }) as unknown as typeof message.warning;
const goals = () => ros.sentMessages('send_action_goal');
const planner = (msg: Record<string, unknown>) => act(async () => socket.onmessage!({ data: JSON.stringify({ id: goals().at(-1)!.id, ...msg }) }));
const plannerAt = (pose: Record<string, number>, blocked = '') => planner({
    op: 'action_feedback', values: { joint_names: Object.keys(pose), positions: Object.values(pose), blocked_joint: blocked },
});
const plannerDone = () => planner({ op: 'action_result', status: 4, result: true, values: { success: true, message: '' } });
const isNear = (a: number, b: number) => Math.abs(a - b) < 1e-3;

beforeEach(async () => {
    assert.ok(await waitFor(() => !!input('Elbow')));
    await giveControl('');
    await ros.receiveMessage('/joint_states', { name: Object.keys(POSE), position: Object.values(POSE) });
    await act(() => wait(250));
    await takeControl();
    assert.ok(await waitFor(() => sentPoses().length > 0 && isNear(sentPoses().at(-1)!.Elbow, POSE.Elbow)));
});

after(async () => {
    await giveControl('');
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('with the TCP locked, a move goes to the planner, which alone commands the joints', async () => {
    await clickLock();
    const before = sentPoses().length;
    await type('Elbow', 40);
    assert.deepEqual(goals().at(-1)!.args, { joint_names: ['Elbow'], positions: [40 * Math.PI / 180], held_link: 'tcp', max_velocity: 0 });
    const planned = { ...POSE, Wrist_Roll: 0.3 };
    await plannerAt(planned);
    await act(() => wait(1200));
    assert.equal(sentPoses().length, before, 'the panel says nothing while the planner moves the joints');
    await plannerDone();
    assert.ok(await waitFor(() => sentPoses().length > before));
    assert.ok(isNear(sentPoses().at(-1)!.Wrist_Roll, planned.Wrist_Roll), 'it then repeats where the planner ended');
    assert.equal(isLocked(), true);
});

test('with the TCP locked, the jaw moves without holding anything', async () => {
    await clickLock();
    await type('Jaw', 60);
    assert.equal(goals().at(-1)!.args!.held_link, '');
    await plannerDone();
});

test('a joint that cannot go further says so', async () => {
    await clickLock();
    await type('Rotation', 80);
    await plannerAt(POSE, 'Rotation');
    await plannerDone();
    assert.ok(warnings.includes('TCP locked: Rotation cannot go further'));
});

test('with the TCP locked, the ghost shows the whole pose the planner would end in', async () => {
    await clickLock();
    previewed = { ...POSE, Elbow: 0.7, Pitch: -0.5 };
    const ghosts = () => ros.publishedMessages('/lucy/target_pose') as { name: string[]; position: number[] }[];
    await type('Elbow', 40);
    assert.ok(await waitFor(() => ghosts().at(-1)?.name.length === Object.keys(previewed).length));
    const shown = Object.fromEntries(ghosts().at(-1)!.name.map((name, i) => [name, ghosts().at(-1)!.position[i]]));
    assert.ok(isNear(shown.Elbow, 0.7) && isNear(shown.Pitch, -0.5), JSON.stringify(shown));
    await clickLock();
    assert.ok(await waitFor(() => ghosts().at(-1)!.name.length === 0), 'unlocking takes the ghost away');
    await plannerDone();
});

test('unlocking in the middle of a move cancels it, and the panel waits for the planner to brake', async () => {
    await clickLock();
    await type('Elbow', 40);
    const before = sentPoses().length;
    await clickLock();
    assert.equal(ros.sentMessages('cancel_action_goal').at(-1)!.id, goals().at(-1)!.id);
    await plannerAt({ ...POSE, Wrist_Roll: 0.2 });
    await act(() => wait(1200));
    assert.equal(sentPoses().length, before);
    await planner({ op: 'action_result', status: 5, result: true, values: { success: false, message: 'cancelled' } });
    assert.ok(await waitFor(() => sentPoses().length > before));
    assert.ok(isNear(sentPoses().at(-1)!.Wrist_Roll, 0.2));
});

test('the lock ends with our control, and does not come back with it', async () => {
    await clickLock();
    await giveControl('');
    assert.equal(button(LOCK)!.disabled, true);
    await takeControl();
    assert.equal(isLocked(), false);
});

test('the other buttons that move the joints are locked with the TCP', async () => {
    const others = ['Reset all joints', 'Random pose', 'Manage poses & animations'].map((label) => () => button(label)).filter((find) => find());
    assert.ok(others.every((find) => !find()!.disabled));
    await clickLock();
    assert.ok(others.every((find) => find()!.disabled));
    await clickLock();
    assert.ok(others.every((find) => !find()!.disabled));
});

test('a robot that declares no TCP has no button', async () => {
    assert.ok(button(LOCK));
    await describeRobot(ARM_URDF.replace(/<lucy_tcp [^>]*>/, ''));
    assert.equal(button(LOCK), null);
});

import { act, render, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { usePlannedMove } from '../src/hooks/usePlannedMove.ts';
import { useWindowsOf, type ControlPage, type ModuleWindow } from '../src/features/panelModules.ts';
import type { JointConstraint } from '../src/features/jointConstraint.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';
import { JointCategory } from '../src/Components/ControlPage/JointCategory.tsx';
import type { JointControlState } from '../src/Constants/robotTypes.ts';

const joint = (name: string): JointControlState => ({ name, currentValue: 0, targetValue: 0, minValue: -1, maxValue: 1, type: 'revolute', category: 'Arm' });
const opposite: JointConstraint = {
    reason: 'a and b are tied',
    heldLinkFor: (name) => (name === 'a' ? 'tip' : ''),
    blockedMessage: (name) => `${name} is stuck`,
};

function fakeBridge() {
    const sent: Record<string, unknown>[] = [];
    const socket: { onmessage: ((event: { data: string }) => void) | null } = { onmessage: null };
    const ros = { socket, callOnConnection: (msg: Record<string, unknown>) => { sent.push(msg); } };
    Object.defineProperty(RosService.getInstance(), 'rosConnection', { get: () => ros, configurable: true });
    const answer = (msg: Record<string, unknown>) => act(async () => socket.onmessage!({ data: JSON.stringify(msg) }));
    const feedback = (id: unknown, a: number) => answer({ op: 'action_feedback', id, values: { joint_names: ['a'], positions: [a], blocked_joint: '' } });
    return { sent, answer, feedback };
}

function moveHarness() {
    const followed: Record<string, number>[] = [];
    const planning: boolean[] = [];
    const followPose = (pose: Record<string, number>) => { followed.push(pose); };
    const onPlanning = (on: boolean) => { planning.push(on); };
    const warn = () => {};
    const props = (constraint: JointConstraint | undefined, isSending = true) => ({ constraint, isSending, followPose, onPlanning, warn });
    return { followed, planning, props };
}

test('a move under a constraint asks the planner to hold the link, and follows it to the end', async () => {
    const { sent, answer, feedback } = fakeBridge();
    const { followed, planning, props } = moveHarness();
    const hook = await renderHook(usePlannedMove, props(opposite));
    await act(async () => hook.result.current('a', 1));
    assert.deepEqual(sent[0].args, { joint_names: ['a'], positions: [1], held_link: 'tip', max_velocity: 0 });
    await feedback(sent[0].id, 0.5);
    await answer({ op: 'action_result', id: sent[0].id, status: 4, result: true, values: { success: true, message: '' } });
    assert.deepEqual(followed, [{ a: 0.5 }]);
    assert.deepEqual(planning, [true, false]);
    await hook.unmount();
});

test('what the planner still says about a replaced move is ignored', async () => {
    const { sent, answer, feedback } = fakeBridge();
    const { followed, planning, props } = moveHarness();
    const hook = await renderHook(usePlannedMove, props(opposite));
    await act(async () => hook.result.current('a', 1));
    await act(async () => hook.result.current('a', -1));
    await feedback(sent[0].id, 0.5);
    await answer({ op: 'action_result', id: sent[0].id, status: 6, result: true, values: { success: false, message: 'replaced' } });
    assert.deepEqual(followed, []);
    assert.equal(planning.includes(false), false);
    await hook.unmount();
});

test('a move whose constraint ends is cancelled, and followed until the planner has braked', async () => {
    const { sent, answer, feedback } = fakeBridge();
    const { followed, planning, props } = moveHarness();
    const hook = await renderHook(usePlannedMove, props(opposite));
    await act(async () => hook.result.current('a', 1));
    await hook.rerender(props(undefined));
    assert.deepEqual(sent.map(({ op }) => op), ['send_action_goal', 'cancel_action_goal']);
    await feedback(sent[0].id, 0.2);
    assert.deepEqual(followed, [{ a: 0.2 }]);
    assert.deepEqual(planning, [true], 'the planner still commands the joints');
    await answer({ op: 'action_result', id: sent[0].id, status: 5, result: true, values: { success: false, message: 'cancelled' } });
    assert.deepEqual(planning, [true, false]);
    await hook.unmount();
});

test('a move is given up at once when control is lost', async () => {
    const { sent } = fakeBridge();
    const { planning, props } = moveHarness();
    const hook = await renderHook(usePlannedMove, props(opposite));
    await act(async () => hook.result.current('a', 1));
    await hook.rerender(props(opposite, false));
    assert.deepEqual(sent.map(({ op }) => op), ['send_action_goal', 'cancel_action_goal']);
    assert.deepEqual(planning, [true, false]);
    await hook.unmount();
});

test('while a module ties the joints, the other modules see Control Robot OFF and cannot move them', async () => {
    const moved: string[] = [];
    const page: ControlPage = {
        isSending: true, joints: [], loadPose: () => moved.push('load'), publishPose: () => moved.push('publish'), moveJointFraction: () => moved.push('fraction'),
    };
    const seen: Record<string, ControlPage> = {};
    const module = (key: string, jointConstraint?: JointConstraint) => ({
        useWindow: (lent: ControlPage): ModuleWindow => {
            seen[key] = lent;
            return { railItem: { key, icon: null, label: key }, window: null, jointConstraint };
        },
    });
    const hook = await renderHook(({ tied }: { tied: boolean }) => useWindowsOf([module('other'), module('holder', tied ? opposite : undefined)], page), { tied: true });
    assert.equal(seen.other.isSending, false);
    seen.other.loadPose({});
    seen.other.publishPose({});
    seen.other.moveJointFraction(1, 'a');
    assert.deepEqual(moved, []);
    assert.equal(seen.holder.isSending, true);

    await hook.rerender({ tied: false });
    assert.equal(seen.other.isSending, true);
    seen.other.publishPose({});
    assert.deepEqual(moved, ['publish']);
    await hook.unmount();
});

test('Reset all is locked while the joints are tied, and each joint keeps its own controls', async () => {
    const view = await render(React.createElement(JointCategory, {
        category: 'Arm', joints: [joint('a')], onJointValueChange: () => {}, onResetCategory: () => {}, showDegrees: true, resetLockedReason: 'tied',
    }));
    const resetAll = [...view.container.querySelectorAll('button')].find((b) => b.textContent === 'Reset all')!;
    assert.equal(resetAll.disabled, true);
    assert.equal(view.container.querySelector<HTMLInputElement>('.ant-input-number-input')!.disabled, false);
    await view.unmount();
});

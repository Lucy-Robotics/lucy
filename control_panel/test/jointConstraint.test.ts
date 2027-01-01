import { act, render, renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useConstrainedMove } from '../src/hooks/useConstrainedMove.ts';
import { useWindowsOf, type ControlPage, type ModuleWindow } from '../src/features/panelModules.ts';
import type { JointConstraint, MoveListener } from '../src/features/jointConstraint.ts';
import { JointCategory } from '../src/Components/ControlPage/JointCategory.tsx';
import type { JointControlState } from '../src/Constants/robotTypes.ts';

const joint = (name: string): JointControlState => ({ name, currentValue: 0, targetValue: 0, minValue: -1, maxValue: 1, type: 'revolute', category: 'Arm' });

function fakeConstraint() {
    const moves: { name: string; value: number; listener: MoveListener; cancelled: boolean }[] = [];
    const constraint: JointConstraint = {
        reason: 'a and b are tied',
        move: (name, value, listener) => {
            const move = { name, value, listener, cancelled: false };
            moves.push(move);
            return () => { move.cancelled = true; };
        },
        preview: async () => null,
        blockedMessage: (name) => `${name} is stuck`,
    };
    return { constraint, moves };
}

function moveHarness() {
    const followed: Record<string, number>[] = [];
    const moving: boolean[] = [];
    const warned: string[] = [];
    const followPose = (pose: Record<string, number>) => { followed.push(pose); };
    const onMoving = (on: boolean) => { moving.push(on); };
    const warn = (text: string) => { warned.push(text); };
    const props = (constraint: JointConstraint | undefined, isSending = true) => ({ constraint, isSending, followPose, onMoving, warn });
    return { followed, moving, warned, props };
}

test('a move under a constraint is made by it, and followed to the end', async () => {
    const { constraint, moves } = fakeConstraint();
    const { followed, moving, warned, props } = moveHarness();
    const hook = await renderHook(useConstrainedMove, props(constraint));
    await act(async () => hook.result.current('a', 1));
    assert.deepEqual([moves[0].name, moves[0].value], ['a', 1]);
    await act(async () => moves[0].listener.onPose({ a: 0.5 }));
    await act(async () => moves[0].listener.onBlocked('a'));
    await act(async () => moves[0].listener.onEnd('a did not move'));
    assert.deepEqual(followed, [{ a: 0.5 }]);
    assert.deepEqual(moving, [true, false]);
    assert.deepEqual(warned, ['a is stuck']);
    await hook.unmount();
});

test('what is still said about a replaced move is ignored', async () => {
    const { constraint, moves } = fakeConstraint();
    const { followed, moving, props } = moveHarness();
    const hook = await renderHook(useConstrainedMove, props(constraint));
    await act(async () => hook.result.current('a', 1));
    await act(async () => hook.result.current('a', -1));
    await act(async () => moves[0].listener.onPose({ a: 0.5 }));
    await act(async () => moves[0].listener.onEnd('replaced'));
    assert.deepEqual(followed, []);
    assert.equal(moving.includes(false), false);
    await hook.unmount();
});

test('a move whose constraint ends is cancelled, and followed until it has stopped', async () => {
    const { constraint, moves } = fakeConstraint();
    const { followed, moving, warned, props } = moveHarness();
    const hook = await renderHook(useConstrainedMove, props(constraint));
    await act(async () => hook.result.current('a', 1));
    await hook.rerender(props(undefined));
    assert.equal(moves[0].cancelled, true);
    await act(async () => moves[0].listener.onPose({ a: 0.2 }));
    assert.deepEqual(followed, [{ a: 0.2 }]);
    assert.deepEqual(moving, [true], 'the constraint still commands the joints');
    await act(async () => moves[0].listener.onEnd('cancelled'));
    assert.deepEqual(moving, [true, false]);
    assert.deepEqual(warned, []);
    await hook.unmount();
});

test('a move is given up at once when control is lost', async () => {
    const { constraint, moves } = fakeConstraint();
    const { moving, props } = moveHarness();
    const hook = await renderHook(useConstrainedMove, props(constraint));
    await act(async () => hook.result.current('a', 1));
    await hook.rerender(props(constraint, false));
    assert.equal(moves[0].cancelled, true);
    assert.deepEqual(moving, [true, false]);
    await hook.unmount();
});

test('while a module ties the joints, the other modules see Control Robot OFF and cannot move them', async () => {
    const moved: string[] = [];
    const { constraint: opposite } = fakeConstraint();
    const page: ControlPage = {
        warn: () => {}, isSending: true, joints: [], loadPose: () => moved.push('load'), publishPose: () => moved.push('publish'), moveJointFraction: () => moved.push('fraction'),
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

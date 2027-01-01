import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sendMoveGoal } from '../moveJoints.ts';
import { RosService } from '@panel/Services/ros/ros.service.ts';

function fakeBridge() {
    const sent: Record<string, unknown>[] = [];
    const socket: { onmessage: ((event: { data: string }) => void) | null } = { onmessage: null };
    const ros = { socket, callOnConnection: (msg: Record<string, unknown>) => { sent.push(msg); } };
    Object.defineProperty(RosService.getInstance(), 'rosConnection', { get: () => ros, configurable: true });
    const answer = (msg: Record<string, unknown>) => socket.onmessage!({ data: JSON.stringify(msg) });
    return { sent, answer };
}

function listener() {
    const heard: unknown[] = [];
    return {
        heard,
        onPose: (pose: Record<string, number>) => { heard.push(pose); },
        onBlocked: (joint: string) => { heard.push(joint); },
        onEnd: (failure?: string) => { heard.push(failure ?? 'done'); },
    };
}

const GOAL = { name: 'a', value: 1, heldLink: 'tip' };

test('a move asks the planner to hold the link, and tells its feedback until the result', () => {
    const { sent, answer } = fakeBridge();
    const heard = listener();
    sendMoveGoal(GOAL, heard);
    assert.deepEqual(sent[0].args, { joint_names: ['a'], positions: [1], held_link: 'tip', max_velocity: 0 });
    const { id } = sent[0];
    answer({ op: 'action_feedback', id, values: { joint_names: ['a'], positions: [0.5], blocked_joint: 'b' } });
    answer({ op: 'action_result', id, status: 4, result: true, values: { success: true, message: '' } });
    answer({ op: 'action_feedback', id, values: { joint_names: ['a'], positions: [0.7], blocked_joint: '' } });
    assert.deepEqual(heard.heard, ['b', { a: 0.5 }, 'done']);
});

test('a move that ran but left a joint short of its target says so', () => {
    const { sent, answer } = fakeBridge();
    const heard = listener();
    sendMoveGoal(GOAL, heard);
    answer({ op: 'action_result', id: sent[0].id, status: 4, result: true, values: { success: false, message: 'a did not reach its target' } });
    assert.deepEqual(heard.heard, ['a did not reach its target']);
});

test('a move the planner gives up says why, and can be cancelled', () => {
    const { sent, answer } = fakeBridge();
    const heard = listener();
    sendMoveGoal(GOAL, heard)();
    assert.deepEqual(sent.map(({ op }) => op), ['send_action_goal', 'cancel_action_goal']);
    answer({ op: 'action_result', id: sent[0].id, status: 5, result: true, values: { success: false, message: 'cancelled' } });
    assert.deepEqual(heard.heard, ['cancelled']);
});

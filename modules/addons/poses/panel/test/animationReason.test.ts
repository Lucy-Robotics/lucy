import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type { ControlPage } from '@panel/features/panelModules.ts';
import poses, { PLAYING_REASON } from '../index.tsx';
import { storageService } from '../storage.service.ts';

const button = (name: string) => [...document.querySelectorAll('button')].find((entry) => entry.textContent?.trim() === name);

test('an animation says that it moves the robot until it stops, and waits while another module does', async () => {
    const neck = { name: 'neck_joint', currentValue: 0.3, targetValue: 0.3, minValue: 0, maxValue: 3, type: 'revolute' as const, category: 'neck' };
    const pose = await storageService.savePose('raised', [neck]);
    await storageService.saveAnimation({ name: 'nod', poseIds: [pose.id], loop: true });
    const published: object[] = [];
    const page: ControlPage = {
        isSending: true, joints: [neck], loadPose: () => {}, publishPose: (joints) => { published.push(joints); },
        moveJointFraction: () => {}, drivingReasons: ['The gamepad moves the arm'],
    };
    let shown: ReturnType<typeof poses.useWindow>;
    const Page = () => {
        shown = poses.useWindow(page);
        return React.createElement(React.Fragment, null, shown.window);
    };
    const view = await render(React.createElement(Page));
    try {
        await act(async () => shown.railItem.onClick!());
        await waitFor(() => !!button('PLAY'));
        await act(async () => button('PLAY')!.click());
        assert.deepEqual([shown!.drivingReason, published], [undefined, []]);
        page.drivingReasons = [];
        await view.rerender(React.createElement(Page));
        await act(async () => button('PLAY')!.click());
        await waitFor(() => published.length > 0, 1000);
        assert.equal(shown!.drivingReason, PLAYING_REASON);
        await act(async () => shown.railItem.onClick!());
        assert.equal(shown!.drivingReason, undefined);
    } finally {
        await view.unmount();
    }
});

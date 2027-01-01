/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { useTopic } from '@panel/hooks/useTopic.ts';
import type { JoyState } from './bindings.ts';
import { JOY_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { isHeld, jointSpeeds, triggerSpeeds } from './jointSpeeds.ts';
import { jointTarget, type Angles } from './jointTarget.ts';
import { readBrowserGamepad } from './useBrowserGamepad.ts';
import { usePageVisible } from './usePageVisible.ts';

export const TICK_MS = 50;
const REACH_MS = 2 * TICK_MS;
const JOY_LOST_MS = 200;
export const DRIVING_REASON = 'The gamepad moves the arm: release the deadman to use the sliders';

export function useJointDrive(page: ControlPage, status: GamepadStatus | null, paused: boolean): { driving: boolean; fine: boolean } {
    const [driving, setDriving] = useState(false);
    const [fine, setFine] = useState(false);
    const latest = useRef({ page, status, paused });
    latest.current = { page, status, paused };
    const robotJoy = useRef<{ joy: JoyState; at: number } | null>(null);
    const live = usePageVisible() && page.isSending && !!status?.actions.some(({ joint }) => joint);

    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', live, (joy) => {
        robotJoy.current = { joy, at: performance.now() };
    });

    useEffect(() => {
        if (!live) return;
        const target = jointTarget();
        const gripping = () => new Set(latest.current.status?.actions.flatMap(({ joint, released_at }) => (joint && released_at ? [joint] : [])));
        let met = new Set<string>();
        let armed = false;
        let isFine = false;
        let wasFineHeld = true;
        let last = performance.now();

        const settle = (pose: Angles | null) => {
            const { page } = latest.current;
            if (!pose || !page.isSending) return;
            page.publishPose(pose, REACH_MS);
            page.loadPose(pose);
        };
        const tick = () => {
            const { page, status, paused } = latest.current;
            const { controls, actions } = status!;
            const now = performance.now();
            const seconds = Math.min(now - last, REACH_MS) / 1000;
            last = now;
            const onRobot = robotJoy.current && now - robotJoy.current.at < JOY_LOST_MS ? robotJoy.current.joy : null;
            const joy = isHeld(onRobot, controls, 'deadman') ? onRobot : readBrowserGamepad()?.joy ?? onRobot;
            const isFineHeld = !joy || !!isHeld(joy, controls, 'fine');
            isFine = !!joy && (isFineHeld && !wasFineHeld ? !isFine : isFine);
            wasFineHeld = isFineHeld;
            setFine(isFine);
            const deadman = isHeld(joy, controls, 'deadman');
            if (!joy || paused || isHeld(joy, controls, 'stop')) armed = false;
            else if (!deadman) armed = true;
            const drives = armed && deadman && page.drivingReasons.every((reason) => reason === DRIVING_REASON);
            setDriving(drives);
            if (!joy || !drives) {
                met = new Set();
                settle(target.stop(page.joints, gripping()));
                return;
            }
            const speeds = {
                ...jointSpeeds(joy, controls, actions, isFine),
                ...triggerSpeeds(joy, controls, actions, page.joints, target.of, met, seconds),
            };
            const pose = target.advance(speeds, page.joints, seconds, gripping());
            if (Object.keys(speeds).length === 0) settle(pose);
            else if (pose) page.publishPose(pose, REACH_MS);
        };
        const timer = setInterval(tick, TICK_MS);
        return () => {
            clearInterval(timer);
            settle(target.stop(latest.current.page.joints, gripping()));
            setDriving(false);
            setFine(false);
        };
    }, [live]);

    return { driving, fine };
}

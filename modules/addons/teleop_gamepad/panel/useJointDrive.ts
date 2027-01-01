/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { useTopic } from '@panel/hooks/useTopic.ts';
import type { JoyState } from './bindings.ts';
import { JOY_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { isHeld, jointSpeeds } from './jointSpeeds.ts';
import { advanced, heldPose, slackOf, stopPose, type Angles } from './jointTarget.ts';
import { readBrowserGamepad } from './useBrowserGamepad.ts';
import { usePageVisible } from './usePageVisible.ts';

export const TICK_MS = 50;
const REACH_MS = 2 * TICK_MS;
const TARGETS_KEPT = 3;
const JOY_LOST_MS = 200;
export const DRIVING_REASON = 'The gamepad moves the arm: release the deadman to use the sliders';

export function useJointDrive(page: ControlPage, status: GamepadStatus | null, paused: boolean): boolean {
    const [driving, setDriving] = useState(false);
    const latest = useRef({ page, status });
    latest.current = { page, status };
    const robotJoy = useRef<{ joy: JoyState; at: number } | null>(null);
    const live = usePageVisible() && page.isSending && !paused && !!status?.actions.some(({ joint }) => joint);

    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', live, (joy) => {
        robotJoy.current = { joy, at: performance.now() };
    });

    useEffect(() => {
        if (!live) return;
        let armed = false;
        let recent: Angles[] = [];
        let slack: Angles = {};
        let last = performance.now();

        const stop = () => {
            const { page } = latest.current;
            if (recent.length === 0) return;
            const here = stopPose(recent, slack, page.joints);
            recent = [];
            if (!page.isSending) return;
            page.publishPose(here, REACH_MS);
            page.loadPose(here);
        };
        const tick = () => {
            const { page, status } = latest.current;
            const { controls, actions } = status!;
            const now = performance.now();
            const seconds = Math.min(now - last, REACH_MS) / 1000;
            last = now;
            const onRobot = robotJoy.current && now - robotJoy.current.at < JOY_LOST_MS ? robotJoy.current.joy : null;
            const joy = isHeld(onRobot, controls, 'deadman') ? onRobot : readBrowserGamepad()?.joy ?? onRobot;
            const deadman = isHeld(joy, controls, 'deadman');
            if (!joy || isHeld(joy, controls, 'stop')) armed = false;
            else if (!deadman) armed = true;
            const drives = armed && deadman && page.drivingReasons.every((reason) => reason === DRIVING_REASON);
            setDriving(drives);
            const speeds = joy && drives ? jointSpeeds(joy, controls, actions) : {};
            if (Object.keys(speeds).length === 0) {
                stop();
                return;
            }
            if (recent.length === 0) {
                recent = [heldPose(page.joints)];
                slack = slackOf(page.joints);
            }
            const target = advanced(recent[recent.length - 1], speeds, page.joints, seconds);
            recent = [...recent, target].slice(-TARGETS_KEPT);
            page.publishPose(target, REACH_MS);
        };
        const timer = setInterval(tick, TICK_MS);
        return () => {
            clearInterval(timer);
            stop();
            setDriving(false);
        };
    }, [live]);

    return driving;
}

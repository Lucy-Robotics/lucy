/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement, useEffect, useRef } from 'react';
import { Button, message, notification } from 'antd';
import { useNavigate } from 'react-router-dom';
import { ROUTES } from '../../../Constants/routes.ts';
import { useRobotInstancesContext } from '../../../contexts/RobotInstancesContext.tsx';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { activateAndApplyPreset } from '../applyActivePreset.ts';
import { bootRoute, type HardwareIdentity } from './calibrationModel.ts';

/** The firmware starts with the stack, so a first "not ready" answer proves nothing. */
const ATTEMPTS = 5;
const RETRY_MS = 3000;

const CALIBRATE_NOTICE = 'lucy-calibrate-notice';

function offerCalibration(text: string, open: () => void): void {
    notification.warning({
        key: CALIBRATE_NOTICE,
        message: 'The robot needs calibration',
        description: text,
        duration: 0,
        btn: createElement(Button, {
            type: 'primary',
            size: 'small',
            onClick: () => {
                notification.destroy(CALIBRATE_NOTICE);
                open();
            },
        }, 'Open Calibrate'),
    });
}

/** On connecting to our own robot, act on which arm is plugged in. Mock and simulation route nowhere. */
export function useBootRouting(): void {
    const navigate = useNavigate();
    const { isConnected } = useRosConnection();
    const isOurRobot = useRobotInstancesContext().isAnotherLucy === false;
    const activationInFlight = useRef(Promise.resolve());

    useEffect(() => {
        if (!isConnected || !isOurRobot) return;
        let cancelled = false;
        let timer: number | undefined;

        const activateBoundPreset = async ({ matched_config: preset }: HardwareIdentity) => {
            const done = message.loading(`Activating ${preset} for this arm…`, 0);
            try {
                const { robot_package: robotPackage } = await HardwareConfigHandler.getConfig('');
                if (cancelled) return;
                await activateAndApplyPreset(robotPackage, preset);
                message.success(`${preset} is active.`);
            } catch (e) {
                offerCalibration(
                    `Could not activate the arm's preset: ${String(e)}`,
                    () => navigate(ROUTES.robotConfiguration),
                );
            } finally {
                done();
            }
        };

        const check = async (attempt: number) => {
            await activationInFlight.current;
            if (cancelled) return;
            let identity: HardwareIdentity;
            try {
                identity = await CalibrationHandler.identity();
            } catch {
                return; // A backend without calibration: nothing to route on.
            }
            if (cancelled) return;

            const route = bootRoute(identity);
            if (route === 'wizard') {
                if (attempt + 1 < ATTEMPTS && identity.state !== 'no_binding') {
                    timer = window.setTimeout(() => void check(attempt + 1), RETRY_MS);
                    return;
                }
                return;
            } else if (route === 'activate') {
                activationInFlight.current = activateBoundPreset(identity);
            }
        };

        void check(0);
        return () => {
            cancelled = true;
            window.clearTimeout(timer);
        };
    }, [isConnected, isOurRobot, navigate]);
}

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement, useEffect } from 'react';
import { Button, message, notification } from 'antd';
import { useNavigate } from 'react-router-dom';
import { ROUTES } from '../../../Constants/routes.ts';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { startConfigurePipeline } from '../../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { retryWhileServiceMissing } from '../../../Services/ros/serviceStartup.ts';
import { bootRoute, type HardwareIdentity } from './calibrationModel.ts';

/** The firmware starts with the stack, so a first "not ready" answer proves nothing. */
const ATTEMPTS = 5;
const RETRY_MS = 3000;

async function activateBoundPreset(identity: HardwareIdentity): Promise<void> {
    const { robot_package: robotPackage } = await HardwareConfigHandler.getConfig('');
    const done = await HardwareConfigHandler.activateConfig(identity.matched_config, robotPackage);
    if (!done.success) throw new Error(done.message);
    const result = await startConfigurePipeline({
        robot_package: robotPackage,
        mapping_file: '',
        boards_to_flash: [],
        dry_run: false,
        build_only: false,
    }).promise;
    if (!result.success) throw new Error(result.message);
}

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

/** On connecting, act on which arm is plugged in. Mock and simulation route nowhere. */
export function useBootRouting(): void {
    const navigate = useNavigate();
    const { isConnected } = useRosConnection();

    useEffect(() => {
        if (!isConnected) return;
        let cancelled = false;
        let timer: number | undefined;

        const check = async (attempt: number) => {
            let identity: HardwareIdentity;
            try {
                identity = await retryWhileServiceMissing(() => CalibrationHandler.identity(), {
                    stillWanted: () => !cancelled,
                });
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
                const done = message.loading(`Activating ${identity.matched_config} for this arm…`, 0);
                try {
                    await activateBoundPreset(identity);
                    message.success(`${identity.matched_config} is active.`);
                } catch (e) {
                    offerCalibration(
                        `Could not activate the arm's preset: ${String(e)}`,
                        () => navigate(ROUTES.robotConfiguration),
                    );
                } finally {
                    done();
                }
            }
        };

        void check(0);
        return () => {
            cancelled = true;
            window.clearTimeout(timer);
        };
    }, [isConnected, navigate]);
}

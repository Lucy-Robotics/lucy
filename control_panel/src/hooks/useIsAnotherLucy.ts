/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useActiveHardwareRos } from '../contexts/ActiveHardwareRosContext.tsx';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { robotTemplateOf } from '../Services/lucyd/instances.ts';
import { shortName } from '../Services/lucyd/launch.ts';
import { LOCAL_HOST } from '../Services/lucyd/localHost.ts';
import { HARDWARE_BACKEND } from '../Utils/backendSwitchMenu.ts';

/**
 * The robot that answers is not the one lucyd runs: two lucyds can give their lucy_api the same port.
 * Null until lucyd and the robot have told enough to know. Without lucyd there is nothing to compare: false,
 * but a phone is refused by lucyd even when it runs a robot: null.
 */
export function useIsAnotherLucy(): boolean | null {
    const { status, isAsking, modules, running, selected } = useRobotInstancesContext();
    const { serverRobotPackage, described, simulated } = useActiveHardwareRos();
    if (isAsking) return null;
    if (!running) {
        if (status !== 'connected') return LOCAL_HOST.test(window.location.host) ? false : null;
        // lucyd lists an instance before its units: until they are there, a robot may be running.
        const isLoading = modules.length === 0 || (selected !== undefined && robotTemplateOf(modules, selected) === undefined);
        return isLoading ? null : false;
    }
    if (status !== 'connected' || selected === undefined) return null;
    if (running.instance !== selected) return false;
    if (serverRobotPackage !== '' && serverRobotPackage !== running.robot) return true;
    if (described && simulated === (shortName(running.backend) === HARDWARE_BACKEND)) return true;
    return serverRobotPackage !== '' && described ? false : null;
}

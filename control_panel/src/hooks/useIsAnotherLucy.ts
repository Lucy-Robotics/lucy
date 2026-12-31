/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useActiveHardwareRos } from '../contexts/ActiveHardwareRosContext.tsx';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { shortName } from '../Services/lucyd/launch.ts';
import { HARDWARE_BACKEND } from '../Utils/backendSwitchMenu.ts';

/** The robot that answers is not the one lucyd runs: two lucyds can give their lucy_api the same port. */
export function useIsAnotherLucy(): boolean {
    const { status, running, selected } = useRobotInstancesContext();
    const { serverRobotPackage, described, simulated } = useActiveHardwareRos();
    if (status !== 'connected' || !running || running.instance !== selected) return false;
    return (serverRobotPackage !== '' && serverRobotPackage !== running.robot)
        || (described && simulated === (shortName(running.backend) === HARDWARE_BACKEND));
}

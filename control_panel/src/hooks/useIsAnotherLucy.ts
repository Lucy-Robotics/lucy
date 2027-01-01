/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { useActiveHardwareRos } from '../contexts/ActiveHardwareRosContext.tsx';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { isRobotListed } from '../Services/lucyd/instances.ts';
import { robotOfInstance, shortName } from '../Services/lucyd/launch.ts';
import { HARDWARE_BACKEND } from '../Utils/backendSwitchMenu.ts';

function useComparisonWithLucyd(): boolean | null {
    const { status, isAsking, modules, instances, running, selected } = useRobotInstancesContext();
    const { serverRobotPackage, described, simulated } = useActiveHardwareRos();
    if (isAsking) return null;
    const robot = selected === undefined ? running : robotOfInstance(modules, instances, selected);
    if (!robot) {
        // lucyd lists an instance before its units: until they are there, a robot may be running.
        const isLoading = modules.length === 0 || (selected !== undefined && !isRobotListed(modules, selected));
        return status === 'connected' && isLoading ? null : false;
    }
    if (status !== 'connected' || selected === undefined) return null;
    if (serverRobotPackage !== '' && serverRobotPackage !== robot.robot) return true;
    if (described && simulated === (shortName(robot.backend) === HARDWARE_BACKEND)) return true;
    return serverRobotPackage !== '' && described ? false : null;
}

/**
 * The robot that answers is not the one lucyd runs: two lucyds can give their lucy_api the same port.
 * Null until lucyd and the robot have told enough to know. Without lucyd there is nothing to compare: false.
 * A phone never reaches lucyd: false too, or its own arm would wait for a preset nobody activates.
 */
export function useIsAnotherLucy(): boolean | null {
    const { status } = useRobotInstancesContext();
    const { serverRobotPackage, described } = useActiveHardwareRos();
    const compared = useComparisonWithLucyd();
    const [lastCompared, setLastCompared] = useState<boolean | null>(null);
    const isRobotKnown = serverRobotPackage !== '' && described;
    const confirmed = isRobotKnown ? compared ?? lastCompared : null;
    if (confirmed !== lastCompared) setLastCompared(confirmed);
    return status === 'connected' ? compared : compared ?? confirmed;
}

/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ControllerJointConfig, JointLimitRad } from '../Constants/rosConfig';
import type { UrdfJointLimitRad } from '../hooks/useUrdfJointLimits';
import { DEFAULT_ACTUATOR_MAPPING, servoRadToJointRad } from './actuatorJointMapping.ts';
import { declaresSimulated } from './robotCapabilities.ts';

export function isMockHardware(urdfXml: string): boolean {
    return /<plugin>\s*lucy_emulator_control\/EmulatorSystem\s*<\/plugin>/.test(urdfXml);
}

/** A simulator moves the joints, not a real robot. One that runs the plugin of the real robot declares it in its capabilities. */
export function isSimulated(urdfXml: string): boolean {
    return isMockHardware(urdfXml) || /<plugin>\s*gz_ros2_control\/GazeboSimSystem\s*<\/plugin>/.test(urdfXml)
        || declaresSimulated(new DOMParser().parseFromString(urdfXml, 'text/xml').documentElement);
}

const UNBOUNDED_JOINT_RANGE_RAD: UrdfJointLimitRad = { lowerRad: -Math.PI, upperRad: Math.PI };

function jointSpaceLimit(lim: JointLimitRad | undefined, urdf: UrdfJointLimitRad | undefined, start: number | undefined): JointLimitRad {
    let range = urdf ?? UNBOUNDED_JOINT_RANGE_RAD;
    if (!urdf && lim) {
        const a = servoRadToJointRad(lim.minRad, lim.mapping);
        const b = servoRadToJointRad(lim.maxRad, lim.mapping);
        range = { lowerRad: Math.min(a, b), upperRad: Math.max(a, b) };
    }
    const rest = start ?? (lim ? servoRadToJointRad(lim.defaultRad, lim.mapping) : 0);
    return {
        minRad: range.lowerRad,
        maxRad: range.upperRad,
        defaultRad: Math.min(range.upperRad, Math.max(range.lowerRad, rest)),
        mapping: DEFAULT_ACTUATOR_MAPPING,
    };
}

export function toJointSpace(
    configs: ControllerJointConfig[],
    urdfLimits: Map<string, UrdfJointLimitRad>,
    startPose: Map<string, number> = new Map(),
): ControllerJointConfig[] {
    return configs.map((c) => {
        const jointLimits = Object.fromEntries(
            c.joints.map((name) => [name, jointSpaceLimit(c.jointLimits?.[name], urdfLimits.get(name), startPose.get(name))]),
        );
        return { ...c, jointLimits };
    });
}

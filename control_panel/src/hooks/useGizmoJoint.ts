/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useState } from 'react';
import type { URDFRobot } from 'urdf-loader';
import { findTurningJoint, type ActuatedJointNames } from '../Utils/robotModel.utils';

export function useGizmoJoint(robot: URDFRobot | null, actuatedJointNames: ActuatedJointNames | undefined, isOn: boolean) {
    const [partName, setPartName] = useState<string | null>(null);

    useEffect(() => () => setPartName(null), [robot, isOn]);

    return {
        gizmoJoint: useMemo(
            () => (isOn ? findTurningJoint(partName, robot, actuatedJointNames) : null),
            [isOn, partName, robot, actuatedJointNames],
        ),
        toggleGizmo: (clicked: string) => setPartName(shown => (isOn && shown !== clicked ? clicked : null)),
        hideGizmo: () => setPartName(null),
    };
}

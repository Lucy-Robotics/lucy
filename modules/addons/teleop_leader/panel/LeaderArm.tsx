/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { RobotFKModel } from '@panel/Components/RobotFKModel.tsx';
import type { ArmLook } from '@panel/features/panelModules.ts';
import { useThemeColors3D } from '@panel/hooks/useThemeColors3D.ts';
import { ANGLE_NOISE_RAD, withinNoise } from '@panel/Utils/servoNoise.ts';
import type { PoseStore } from './railItem.tsx';

const TRIGGER_TRAVEL = Math.PI / 4;

const NO_ANGLES = new Map<string, number>();

function showPose({ model, triggerJoint }: ArmLook, pose: Record<string, number>) {
    for (const [name, value] of Object.entries(pose)) {
        const joint = model.joints[name];
        if (!joint) continue;
        if (name === triggerJoint) {
            const { lower, upper } = joint.limit;
            const share = upper > lower ? (value - lower) / (upper - lower) : 0;
            joint.setJointValue(Math.min(Math.max(share, 0), 1) * TRIGGER_TRAVEL);
        } else {
            joint.setJointValue(value);
        }
    }
}

interface LeaderArmProps {
    leader: ArmLook | null;
    store: PoseStore;
    serial?: string;
    device?: string;
}

export function LeaderArm({ leader, store, serial, device }: LeaderArmProps) {
    const focusColor = useThemeColors3D().accent;
    const invalidate = useThree((state) => state.invalidate);
    useEffect(() => {
        let drawn: Record<string, number> = {};
        return store.subscribe((pose) => {
            if (Object.entries(pose).every(([name, value]) => withinNoise(drawn[name], value, ANGLE_NOISE_RAD))) return;
            drawn = pose;
            invalidate();
        });
    }, [store, invalidate]);
    useFrame(() => {
        const pose = store.get();
        if (leader && pose) showPose(leader, pose);
    });
    return leader && (
        <RobotFKModel
            robot={leader.model}
            jointAngles={NO_ANGLES}
            focusColor={focusColor}
            partsClickable={false}
            arm={serial ? { serial, port: device ?? '' } : null}
        />
    );
}

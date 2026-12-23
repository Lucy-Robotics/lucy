/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import { useRobotModel } from '@panel/hooks/useRobotModel.ts';
import { RobotFKModel } from '@panel/Components/RobotFKModel.tsx';
import { useThemeColors3D } from '@panel/hooks/useThemeColors3D.ts';
import { useArmLook } from '@panel/hooks/useArmLook.ts';
import { ANGLE_NOISE_RAD, withinNoise } from '@panel/Utils/servoNoise.ts';
import type { PoseStore } from './railItem.tsx';

const TRIGGER_TRAVEL = Math.PI / 4;

const NO_ANGLES = new Map<string, number>();

function LeaderRobot({ store, serial, device }: { store: PoseStore; serial?: string; device?: string }) {
    const { robot, loading } = useRobotModel();
    const focusColor = useThemeColors3D().accent;
    const invalidate = useThree((state) => state.invalidate);
    const leader = useArmLook(loading ? null : robot, 'leader');
    const [posedModel, setPosedModel] = useState<object | null>(null);
    useEffect(() => {
        if (!leader) return;
        const { model, triggerJoint } = leader;
        const shown = new Map<string, number>();
        const show = (pose: Record<string, number>) => {
            if (Object.entries(pose).every(([name, value]) => withinNoise(shown.get(name), value, ANGLE_NOISE_RAD))) return;
            for (const [name, value] of Object.entries(pose)) {
                shown.set(name, value);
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
            invalidate();
            setPosedModel(model);
        };
        const latest = store.get();
        if (latest) show(latest);
        return store.subscribe(show);
    }, [leader, store, invalidate]);
    return leader && (
        <group visible={posedModel === leader.model}>
            <RobotFKModel
                robot={leader.model}
                jointAngles={NO_ANGLES}
                focusColor={focusColor}
                partsClickable={false}
                arm={serial ? { serial, port: device ?? '' } : null}
            />
        </group>
    );
}

export default function LeaderView({ store, serial, device }: { store: PoseStore; serial?: string; device?: string }) {
    return (
        <Canvas
            frameloop="demand"
            style={{ width: '100%', height: '100%', background: 'var(--color-main)' }}
            camera={{ position: [0.45, 0.35, 0.45], near: 0.01, far: 20, fov: 45 }}
        >
            <ambientLight intensity={0.8} />
            <directionalLight position={[3, 4, 2]} intensity={1} />
            <LeaderRobot store={store} serial={serial} device={device} />
            <OrbitControls makeDefault target={[0, 0.15, 0]} />
        </Canvas>
    );
}

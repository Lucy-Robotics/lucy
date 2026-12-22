/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Canvas } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import { useRobotModel } from '@panel/hooks/useRobotModel.ts';
import { useArmLook } from '@panel/hooks/useArmLook.ts';
import { LeaderArm } from './LeaderArm.tsx';
import type { PoseStore } from './railItem.tsx';

function LeaderRobot({ store, serial, device }: { store: PoseStore; serial?: string; device?: string }) {
    const { robot, loading } = useRobotModel();
    const leader = useArmLook(loading ? null : robot, 'leader');
    return <LeaderArm leader={leader} store={store} serial={serial} device={device} />;
}

function LeaderRobot(props: LeaderArmProps) {
    const { robot, loading } = useRobotModel();
    const leader = useArmLook(loading ? null : robot, 'leader');
    return leader && <PosedLeader leader={leader} {...props} />;
}

export default function LeaderView({ store, serial, device }: LeaderArmProps) {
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

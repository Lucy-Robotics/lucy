/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useState } from 'react';
import * as THREE from 'three';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import { useRobotModel } from '@panel/hooks/useRobotModel.ts';
import { isURDFJoint, isURDFLink, isURDFVisual } from '@panel/Utils/robotModel.utils';
import { getMaterialState } from '@panel/Utils/robotMaterialState.ts';
import { RobotFKModel } from '@panel/Components/RobotFKModel.tsx';
import { useThemeColors3D } from '@panel/hooks/useThemeColors3D.ts';
import { armColor } from '@panel/features/hardwareConfiguration/calibration/armColor.ts';
import { parseMeshGlb } from '@panel/Services/meshes/parseMeshGlb.ts';
import { ANGLE_NOISE_RAD, withinNoise } from '@panel/Utils/servoNoise.ts';
import type { PoseStore } from './railItem.tsx';
import handleUrl from './meshes/Handle_SO101.stl.glb?url';
import triggerUrl from './meshes/Trigger_SO101.stl.glb?url';
import wristRollUrl from './meshes/Wrist_Roll_SO101.stl.glb?url';

type LeaderMeshes = { handle: THREE.Object3D; trigger: THREE.Object3D; wristRoll: THREE.Object3D };

let leaderMeshes: Promise<LeaderMeshes | null> | null = null;
function loadLeaderMeshes(): Promise<LeaderMeshes | null> {
    const load = (url: string) => fetch(url).then((r) => r.arrayBuffer()).then(parseMeshGlb);
    leaderMeshes ??= Promise.all([load(handleUrl), load(triggerUrl), load(wristRollUrl)])
        .then(([handle, trigger, wristRoll]) => ({ handle, trigger, wristRoll }))
        .catch((e) => {
            console.warn('[teleop_leader] leader meshes not loaded, showing the follower parts:', e);
            return null;
        });
    return leaderMeshes;
}

const TRIGGER_TRAVEL = Math.PI / 4;

function meshFile(visual: THREE.Object3D): string {
    const node = (visual as THREE.Object3D & { urdfNode?: Element | null }).urdfNode;
    return node?.querySelector('mesh')?.getAttribute('filename') ?? '';
}

function swapVisual(visual: THREE.Object3D, parts: THREE.Object3D[], rpy: [number, number, number]) {
    let material: THREE.Material | THREE.Material[] | undefined;
    visual.traverse((obj) => { if (!material && (obj as THREE.Mesh).isMesh) material = (obj as THREE.Mesh).material; });
    visual.clear();
    visual.position.set(0, 0, 0);
    visual.rotation.set(rpy[0], rpy[1], rpy[2], 'ZYX');
    for (const part of parts) {
        const copy = part.clone();
        if (material) copy.traverse((obj) => { if ((obj as THREE.Mesh).isMesh) (obj as THREE.Mesh).material = material!; });
        visual.add(copy);
    }
}

function dressAsLeader(robot: THREE.Object3D, meshes: LeaderMeshes): string | null {
    let triggerJoint: string | null = null;
    const visuals: THREE.Object3D[] = [];
    robot.traverse((obj) => { if (isURDFVisual(obj)) visuals.push(obj); });
    for (const visual of visuals) {
        const file = meshFile(visual);
        if (file.endsWith('wrist_roll_follower_so101_v1.stl')) {
            swapVisual(visual, [meshes.wristRoll, meshes.handle], [Math.PI, 0, 0]);
        } else if (file.endsWith('moving_jaw_so101_v1.stl')) {
            swapVisual(visual, [meshes.trigger], [Math.PI, 0, 2.44346095279]);
            const joint = visual.parent?.parent;
            if (joint && isURDFJoint(joint)) triggerJoint = joint.name;
        }
    }
    return triggerJoint;
}

const NO_ANGLES = new Map<string, number>();

function LeaderRobot({ store, serial, device }: { store: PoseStore; serial?: string; device?: string }) {
    const { robot, loading } = useRobotModel();
    const focusColor = useThemeColors3D().accent;
    const invalidate = useThree((state) => state.invalidate);
    const [meshes, setMeshes] = useState<LeaderMeshes | null | undefined>(undefined);
    useEffect(() => { void loadLeaderMeshes().then(setMeshes); }, []);
    const leader = useMemo(() => {
        if (!robot || loading || meshes === undefined) return null;
        const copy = robot.clone();
        const { originals } = getMaterialState(robot);
        const sourceMeshes: THREE.Mesh[] = [];
        robot.traverse((obj) => { if ((obj as THREE.Mesh).isMesh) sourceMeshes.push(obj as THREE.Mesh); });
        let index = 0;
        copy.traverse((obj) => {
            const source = sourceMeshes[index];
            if (!(obj as THREE.Mesh).isMesh || !source) return;
            (obj as THREE.Mesh).material = originals.get(source) ?? source.material;
            index += 1;
        });
        const overlays: THREE.Object3D[] = [];
        copy.traverse((obj) => {
            if (obj.parent && isURDFLink(obj.parent) && !isURDFJoint(obj) && !isURDFVisual(obj)) overlays.push(obj);
        });
        overlays.forEach((obj) => obj.removeFromParent());
        return { model: copy, triggerJoint: meshes ? dressAsLeader(copy, meshes) : null };
    }, [robot, loading, meshes]);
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
        };
        const latest = store.get();
        if (latest) show(latest);
        return store.subscribe(show);
    }, [leader, store, invalidate]);
    return leader && (
        <RobotFKModel
            robot={leader.model}
            jointAngles={NO_ANGLES}
            focusColor={focusColor}
            partsClickable={false}
            boardColor={armColor(serial)}
            boardPort={device || undefined}
        />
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

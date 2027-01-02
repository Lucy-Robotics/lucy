/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useContext, useMemo } from 'react';
import type { ThreeEvent } from '@react-three/fiber';
import type * as THREE from 'three';
import type { URDFJoint, URDFRobot } from 'urdf-loader';
import { useJointDrag, type JointDragOptions } from '../hooks/useJointDrag';
import { JointMoveContext, useJointMove } from '../hooks/useJointMove';
import { robotPartNames } from '../Utils/robotParts';
import { findTurningJoint, type ActuatedJointNames } from '../Utils/robotModel.utils';
import { JointAngleLabel } from './JointAngleLabel';

export interface JointDragProps extends JointDragOptions {
    robot: URDFRobot;
    ghost: URDFRobot | null;
    actuatedJointNames?: ActuatedJointNames;
    children: React.ReactNode;
}

export const JointDrag: React.FC<JointDragProps> = ({ robot, ghost, actuatedJointNames, children, ...options }) => {
    const move = useJointMove(useContext(JointMoveContext));
    const partNameOf = useMemo(() => robotPartNames(robot, actuatedJointNames), [robot, actuatedJointNames]);
    const { dragged, startDrag } = useJointDrag(robot, options);

    const grabbedJoint = (object: THREE.Object3D): URDFJoint | null => {
        const model = ghost?.getObjectById(object.id) ? ghost : robot;
        return findTurningJoint(partNameOf(object), model, actuatedJointNames);
    };

    const handlePointerDown = (press: ThreeEvent<PointerEvent>) => {
        const joint = press.object === press.intersections[0].object ? grabbedJoint(press.object) : null;
        if (joint) startDrag(press, joint);
    };

    return (
        <group onPointerDown={handlePointerDown}>
            {children}
            {dragged && move && <JointAngleLabel joint={dragged} angle={move.value} />}
        </group>
    );
};

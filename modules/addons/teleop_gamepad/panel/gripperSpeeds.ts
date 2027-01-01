/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Matrix3, Quaternion, Vector3, type Object3D } from 'three';
import URDFLoader, { type URDFJoint } from 'urdf-loader';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { robotTcps } from '@panel/Utils/robotTcps.ts';
import type { Angles } from './jointTarget.ts';

const DAMPING_M = 0.02;
const FASTEST_RAD_PER_S = Math.PI / 2;
const AT_LIMIT_RAD = 1e-3;
const LIFT_M_PER_S = 0.05;
const TOO_LOW_M = 0.003;
const OFF_LINE_WEIGHT = 5;
const STRETCHED_SHARE = 0.1;
const EASY_SHARE = 0.5;
const HOLDING = 1e-3;

function turningJoints(end: Object3D): URDFJoint[] {
    const joints: URDFJoint[] = [];
    for (let part: Object3D | null = end.parent; part; part = part.parent) {
        const joint = part as URDFJoint;
        if (joint.isURDFJoint && joint.jointType !== 'fixed') joints.push(joint);
    }
    return joints;
}

function dampedSpeeds(columns: Vector3[], velocity: Vector3): number[] {
    const matrix = new Matrix3().identity().multiplyScalar(DAMPING_M ** 2);
    for (const { x, y, z } of columns) {
        [x * x, x * y, x * z, x * y, y * y, y * z, x * z, y * z, z * z].forEach((value, i) => { matrix.elements[i] += value; });
    }
    const solved = velocity.clone().applyMatrix3(matrix.invert());
    return columns.map((column) => column.dot(solved));
}

function speedsAlong(columns: Vector3[], wanted: Vector3): number[] {
    const line = wanted.clone().normalize();
    const weighted = columns.map((column) => column.clone().multiplyScalar(OFF_LINE_WEIGHT)
        .addScaledVector(line, (1 - OFF_LINE_WEIGHT) * line.dot(column)));
    return dampedSpeeds(weighted, wanted);
}

const moved = (columns: Vector3[], speeds: number[]) =>
    columns.reduce((sum, column, i) => sum.addScaledVector(column, speeds[i]), new Vector3());

export function gripperArm(urdf: string, lowestM: number) {
    const loader = new URDFLoader();
    loader.parseVisual = false;
    loader.parseCollision = false;
    const robot = loader.parse(urdf);
    const tip = robot.links[robotTcps(robot.urdfRobotNode).at(0)?.link ?? ''];
    if (!tip) return null;
    const turning = turningJoints(tip);

    const tipAt = (angles: number[]) => {
        turning.forEach((joint, i) => joint.setJointValue(angles[i]));
        robot.updateMatrixWorld(true);
        const point = new Vector3().setFromMatrixPosition(tip.matrixWorld);
        const columns = turning.map((joint) => joint.axis.clone()
            .applyQuaternion(joint.getWorldQuaternion(new Quaternion()))
            .cross(point.clone().sub(new Vector3().setFromMatrixPosition(joint.matrixWorld))));
        return { point, columns };
    };

    return {
        speeds(
            velocity: Vector3, others: Angles, ownJoints: ReadonlySet<string>, joints: JointControlState[],
            targetOf: (joint: JointControlState) => number, seconds: number,
        ): Angles {
            const states = turning.map(({ urdfName }) => joints.find((joint) => joint.name === urdfName));
            if (states.some((state) => state?.actualValue === undefined)) return {};
            const angles = states.map((state) => targetOf(state!));
            const isAtLimit = (i: number, angle: number, speed: number) =>
                (speed > 0 ? states[i]!.maxValue - angle : angle - states[i]!.minValue) < AT_LIMIT_RAD;
            const otherSpeeds = turning.map(({ urdfName }, i) => {
                const speed = others[urdfName] ?? 0;
                return isAtLimit(i, angles[i], speed) ? 0 : speed;
            });
            if (velocity.lengthSq() === 0 && otherSpeeds.every((speed) => speed === 0)) return {};

            const measured = tipAt(states.map((state) => state!.actualValue!));
            const { point, columns } = tipAt(angles);
            const height = Math.min(point.z, measured.point.z);
            const lowering = moved(columns, otherSpeeds).z;
            const wanted = velocity.clone();
            wanted.z = Math.max(wanted.z, Math.min(LIFT_M_PER_S, (lowestM - height) / Math.max(seconds, 1e-3)) - lowering);
            if (wanted.lengthSq() === 0) return {};

            const solve = (from: number[], at: Vector3[]) => {
                const pushed = new Map<number, number>();
                const isFree = (i: number) => !pushed.has(i) && !ownJoints.has(turning[i].urdfName);
                const free = () => at.map((column, i) => (isFree(i) ? column : new Vector3()));
                let found = speedsAlong(free(), wanted);
                for (let pass = 0; pass < turning.length; pass += 1) {
                    found.forEach((speed, i) => {
                        if (isFree(i) && speed !== 0 && isAtLimit(i, from[i], speed)) pushed.set(i, speed);
                    });
                    found = speedsAlong(free(), wanted);
                }
                const tipSpeed = moved(free(), found);
                return { found: found.map((speed, i) => pushed.get(i) ?? speed), tipSpeed, share: tipSpeed.dot(wanted) / wanted.lengthSq() };
            };
            const here = solve(angles, columns);
            const cap = Math.min(1, FASTEST_RAD_PER_S / Math.max(...here.found.map(Math.abs)));
            const next = angles.map((angle, i) =>
                Math.min(states[i]!.maxValue, Math.max(states[i]!.minValue, angle + here.found[i] * cap * seconds)));
            const { share } = solve(next, tipAt(next).columns);
            const ease = share < here.share ? Math.min(1, Math.max(HOLDING, (share - STRETCHED_SHARE) / (EASY_SHARE - STRETCHED_SHARE))) : 1;

            const isSinking = height < lowestM - TOO_LOW_M && here.tipSpeed.z * cap * ease + lowering < 0;
            return Object.fromEntries(turning.flatMap(({ urdfName }, i) => {
                if (!ownJoints.has(urdfName)) return [[urdfName, here.found[i] * cap * ease]];
                return isSinking && columns[i].z * otherSpeeds[i] < 0 ? [[urdfName, 0]] : [];
            }));
        },
    };
}

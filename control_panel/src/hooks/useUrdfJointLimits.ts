/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useState } from 'react';
import { RobotDescriptionHandler } from '../Services/ros/handlers/RobotDescription.handler';
import { isMockHardware, isSimulated } from '../Utils/jointSpace';
import { declaresSimulated } from '../Utils/robotCapabilities.ts';

export interface UrdfJointLimitRad {
  lowerRad: number;
  upperRad: number;
}

/** Parse URDF XML for revolute/prismatic joint limits (radians). */
export function parseUrdfJointLimits(urdfXml: string): Map<string, UrdfJointLimitRad> {
  const out = new Map<string, UrdfJointLimitRad>();
  if (!urdfXml.trim()) return out;

  const doc = new DOMParser().parseFromString(urdfXml, 'text/xml');
  const parseError = doc.querySelector('parsererror');
  if (parseError) {
    console.warn('useUrdfJointLimits: failed to parse robot_description XML');
    return out;
  }

  const joints = doc.querySelectorAll('joint');
  joints.forEach((jointEl) => {
    const name = jointEl.getAttribute('name');
    if (!name) return;
    const type = jointEl.getAttribute('type');
    if (type !== 'revolute' && type !== 'prismatic') return;

    const limitEl = jointEl.querySelector('limit');
    if (!limitEl) return;

    const lower = Number(limitEl.getAttribute('lower'));
    const upper = Number(limitEl.getAttribute('upper'));
    if (!Number.isFinite(lower) || !Number.isFinite(upper) || lower >= upper) return;

    out.set(name, { lowerRad: lower, upperRad: upper });
  });

  return out;
}

/** The servo offset (radians) each joint runs with, from the ros2_control block. */
function parseRunningOffsets(urdfXml: string): Map<string, number> {
  const out = new Map<string, number>();
  if (!urdfXml.trim()) return out;
  const doc = new DOMParser().parseFromString(urdfXml, 'text/xml');
  doc.querySelectorAll('ros2_control joint').forEach((joint) => {
    const offset = parseFloat(joint.querySelector('param[name="offset"]')?.textContent ?? '');
    if (Number.isFinite(offset)) out.set(joint.getAttribute('name') ?? '', offset);
  });
  return out;
}

/** Where a simulator starts the joints, such as around the object to grab. The other backends ignore it. */
export function parseStartPose(urdfXml: string): Map<string, number> {
  const robot = new DOMParser().parseFromString(urdfXml, 'text/xml').documentElement;
  const pose = declaresSimulated(robot) && robot.querySelector('lucy_start_pose');
  return new Map(Array.from(pose ? pose.attributes : [], ({ name, value }) => [name, Number(value)]));
}

export interface RobotDescription {
  jointLimits: Map<string, UrdfJointLimitRad>;
  startPose: Map<string, number>;
  runningOffsets: Map<string, number>;
  /** False until /robot_description arrives. */
  simulated: boolean;
  emulated: boolean;
}

/**
 * Follow the robot description and expose URDF joint limits in radians,
 * the offsets the controllers run with and whether the robot is simulated.
 */
export function useRobotDescription(isConnected: boolean): RobotDescription {
  const [urdf, setUrdf] = useState('');

  useEffect(() => {
    if (!isConnected) {
      setUrdf('');
      return;
    }
    return RobotDescriptionHandler.getInstance().subscribe((v) => setUrdf(v ?? ''));
  }, [isConnected]);

  return useMemo(() => ({
    jointLimits: parseUrdfJointLimits(urdf),
    startPose: parseStartPose(urdf),
    runningOffsets: parseRunningOffsets(urdf),
    simulated: isSimulated(urdf),
    emulated: isMockHardware(urdf),
  }), [urdf]);
}

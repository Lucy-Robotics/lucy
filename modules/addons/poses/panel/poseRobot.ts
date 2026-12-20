/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { SavedAnimation, SavedPose } from './storage.service.ts';

/** Poses saved before they carried a robot belong to any robot that has one of their joints. */
export const isPoseOfRobot = (pose: SavedPose, robot: string | undefined, jointNames: string[]): boolean =>
    pose.robot && robot ? pose.robot === robot : jointNames.some((name) => name in pose.joints);

export const usesAnyPose = (animation: SavedAnimation, poses: SavedPose[]): boolean =>
    animation.poseIds.some((id) => poses.some((pose) => pose.id === id));

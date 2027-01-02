/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { SavedPose } from './storage.service.ts';

export const isPoseOfRobot = (pose: SavedPose, robot: string | undefined, jointNames: string[]): boolean =>
    !robot || (pose.robot ? pose.robot === robot : jointNames.some(name => name in pose.joints));

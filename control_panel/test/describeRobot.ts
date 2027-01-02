/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import { RobotDescriptionHandler } from '../src/Services/ros/handlers/RobotDescription.handler.ts';

/** The robot publishes this description, or none any more. */
export const describeRobot = (urdf: string | null) => act(async () => (
    RobotDescriptionHandler.getInstance() as unknown as { setUrdf: (urdf: string | null) => void }
).setUrdf(urdf));

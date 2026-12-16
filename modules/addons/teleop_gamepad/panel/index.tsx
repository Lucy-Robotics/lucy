/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { PanelModule } from '@panel/features/panelModules.ts';
import { WheelDrive } from './WheelDrive.tsx';

const teleopGamepad: PanelModule = { components: { wheel_drive: WheelDrive } };
export default teleopGamepad;

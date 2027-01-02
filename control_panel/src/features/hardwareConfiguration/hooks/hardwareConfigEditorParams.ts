/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MessageInstance } from 'antd/es/message/interface';
import type { ActiveHardwareFetchResult } from '../../../contexts/ActiveHardwareRosContext.tsx';
import type { ActuatorModelChoices } from '../../../Utils/actuatorModelChoices.ts';

export interface HardwareConfigEditorParams {
    messageApi: MessageInstance;
    /** Mirror `GetConfig.robot_package` into shared context when loading a named preset. */
    recordServerRobotPackage: (robotPackage: string) => void;
    recordServerFlashedMeta: (flashedConfigName: string, flashedAtIso: string) => void;
    refreshSavedConfigs: () => Promise<string | undefined>;
    serverActiveConfigName: string;
    activeHardwareDoc: Record<string, unknown> | null;
    activeHardwareConfigName: string;
    activeHardwareFetchEpoch: number;
    actuatorModelChoices: ActuatorModelChoices;
    refetchActiveHardware: () => Promise<ActiveHardwareFetchResult>;
}

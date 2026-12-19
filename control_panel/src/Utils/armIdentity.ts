/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const SIMULATED_ADAPTER_SERIAL = 'SIMULATED';

export interface ArmIdentity {
    serial: string;
    port: string;
}

const ARM_COLORS = ['#e5484d', '#30a46c', '#8e4ec6', '#f76b15', '#12a594', '#d6409f', '#f2f2f2'];

export function isRealArmSerial(serial: string | null | undefined): serial is string {
    return Boolean(serial) && serial !== SIMULATED_ADAPTER_SERIAL;
}

export function armColor(serial: string | null | undefined): string | null {
    if (!isRealArmSerial(serial)) return null;
    let hash = 0;
    for (const char of serial) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
    return ARM_COLORS[hash % ARM_COLORS.length];
}

export function copyablePort(arm: ArmIdentity | null | undefined): string | undefined {
    return arm && isRealArmSerial(arm.serial) && arm.port ? arm.port : undefined;
}

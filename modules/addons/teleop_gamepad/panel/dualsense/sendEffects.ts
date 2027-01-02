/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { dropDualSense, type HidDevice } from './dualSenseDevice.ts';
import { BLUETOOTH_REPORT_ID, effectsReport, type Effects } from './dualsenseReport.ts';

let sequence = 0;
const overBluetooth = (device: HidDevice) =>
    device.collections.some((collection) => collection.outputReports?.some((report) => report.reportId === BLUETOOTH_REPORT_ID));

export function sendEffects(device: HidDevice, effects: Effects) {
    const { reportId, data } = effectsReport(effects, overBluetooth(device), sequence++);
    device.sendReport(reportId, data).catch(() => dropDualSense(device));
}

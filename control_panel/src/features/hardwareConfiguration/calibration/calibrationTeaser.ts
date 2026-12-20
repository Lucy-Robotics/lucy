/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export type CalibrationTeaser =
    | { kind: 'needs-real-hardware'; message: string }
    | { kind: 'coming-soon'; message: string }
    | { kind: 'guided-setup'; message: string };

export const SETUP_STEPS: readonly string[] = [
    'Plug in your boards. Hold BOOTSEL while plugging in a new one.',
    'Open the Boards tab and pick each connected board.',
    'Check the joint mapping, enable the joints you want, then Build and flash.',
    'Use the servo setup to jog each servo and mark its minimum, maximum and rest.',
    'Flash again to apply the limits, then return home to drive your robot.',
];

/** What the Calibrate tab teases instead of the wizard, or null when the wizard is usable. */
export function calibrationTeaser(
    robotPackage: string,
    supported: boolean,
    mockHardware: boolean,
    guidedSetup = false,
): CalibrationTeaser | null {
    const robot = robotPackage.replace(/_urdf$/, '') || 'robot';
    if (!supported && guidedSetup) {
        return { kind: 'guided-setup', message: `Welcome! Let's set up your ${robot}` };
    }
    if (!supported) {
        return { kind: 'coming-soon', message: `Calibration is coming soon for your ${robot} !` };
    }
    if (mockHardware) {
        return {
            kind: 'needs-real-hardware',
            message: `To calibrate your own ${robot}, restart the stack on the Hardware backend`,
        };
    }
    return null;
}

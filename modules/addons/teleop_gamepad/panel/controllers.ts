/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export type ControllerId = 'xbox' | 'playstation' | 'generic';

export interface ControllerProfile {
    id: ControllerId;
    name: string;
    buttons: string[];
    axes: string[];
    /** Drawn inside a face button instead of its name. */
    glyphs: Record<number, string>;
}

const STICK_AXES = ['Left stick X', 'Left stick Y', 'Right stick X', 'Right stick Y'];
const DPAD = ['D-pad up', 'D-pad down', 'D-pad left', 'D-pad right'];

// The order of game_controller_node, the same for every gamepad: only the names change.
export const CONTROLLERS: ControllerProfile[] = [
    {
        id: 'xbox',
        name: 'Xbox, Logitech F710 (X mode)',
        buttons: ['A', 'B', 'X', 'Y', 'Back', 'Guide', 'Start', 'Left stick press', 'Right stick press', 'LB', 'RB', ...DPAD],
        axes: [...STICK_AXES, 'LT', 'RT'],
        glyphs: {},
    },
    {
        id: 'playstation',
        name: 'PlayStation (DualShock, DualSense)',
        buttons: ['Cross', 'Circle', 'Square', 'Triangle', 'Share', 'PS', 'Options', 'L3', 'R3', 'L1', 'R1', ...DPAD],
        axes: [...STICK_AXES, 'L2', 'R2'],
        glyphs: { 0: '×', 1: '○', 2: '□', 3: '△' },
    },
    { id: 'generic', name: 'Any gamepad (raw values)', buttons: [], axes: [], glyphs: {} },
];

export function controllerProfile(id: string): ControllerProfile {
    return CONTROLLERS.find((profile) => profile.id === id) ?? CONTROLLERS[CONTROLLERS.length - 1];
}

export function recognisedController({ id, standard }: { id: string; standard: boolean }, saved: string): string {
    if (!standard) return 'generic';
    if (/(Vendor: |^)0?54c\b|dualshock|dualsense/i.test(id)) return 'playstation';
    if (/(Vendor: |^)0?45e\b|x-?box|xinput|f710|c21f/i.test(id)) return 'xbox';
    return saved;
}

export const buttonName = (profile: ControllerProfile, index: number) => profile.buttons[index] ?? `Button ${index}`;
export const axisName = (profile: ControllerProfile, index: number) => profile.axes[index] ?? `Axis ${index}`;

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

const STICK_AXES = ['Left stick X', 'Left stick Y'];
const DPAD_AXES = ['D-pad X', 'D-pad Y'];

// Indices of joy_node on Linux: xpad for Xbox pads and the F710 in X mode, hid-playstation for DualShock and DualSense.
export const CONTROLLERS: ControllerProfile[] = [
    {
        id: 'xbox',
        name: 'Xbox, Logitech F710 (X mode)',
        buttons: ['A', 'B', 'X', 'Y', 'LB', 'RB', 'Back', 'Start', 'Guide', 'Left stick press', 'Right stick press'],
        axes: [...STICK_AXES, 'LT', 'Right stick X', 'Right stick Y', 'RT', ...DPAD_AXES],
        glyphs: {},
    },
    {
        id: 'playstation',
        name: 'PlayStation (DualShock, DualSense)',
        buttons: ['Cross', 'Circle', 'Triangle', 'Square', 'L1', 'R1', 'L2', 'R2', 'Share', 'Options', 'PS',
            'L3', 'R3'],
        axes: [...STICK_AXES, 'L2', 'Right stick X', 'Right stick Y', 'R2', ...DPAD_AXES],
        glyphs: { 0: '×', 1: '○', 2: '△', 3: '□' },
    },
    { id: 'generic', name: 'Other gamepad', buttons: [], axes: [], glyphs: {} },
];

export function controllerProfile(id: string): ControllerProfile {
    return CONTROLLERS.find((profile) => profile.id === id) ?? CONTROLLERS[CONTROLLERS.length - 1];
}

export const buttonName = (profile: ControllerProfile, index: number) => profile.buttons[index] ?? `Button ${index}`;
export const axisName = (profile: ControllerProfile, index: number) => profile.axes[index] ?? `Axis ${index}`;

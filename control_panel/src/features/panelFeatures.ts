/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import type { RailItem } from '../Components/ControlPage/CommandRail.tsx';
import type { JointControlState } from '../Constants/robotTypes.ts';

/** What the control page lends to a feature's window. Joint limits and arbitration stay in the page. */
export interface ControlPage {
    /** Control Robot is ON: this client drives the robot. */
    isSending: boolean;
    /** The joints, with `currentValue` in joint radians. */
    joints: JointControlState[];
    /** Sets the sliders to a pose in joint radians, clamped to the servo travel; the page publishes them. */
    loadPose: (joints: Record<string, number>, categoryOrder?: string[]) => void;
    /** Publishes a pose in joint radians at once; does nothing while Control Robot is OFF. */
    publishPose: (joints: Record<string, number>) => void;
    /** Sets a joint to a fraction (0 to 1) of its range; does nothing while Control Robot is OFF. */
    moveJointFraction: (fraction: number, jointName: string) => void;
}

export interface FeatureWindow {
    railItem: RailItem;
    window: ReactNode;
    /** Rail group of the button: the window group unless 'pose'. */
    group?: 'pose';
    /** Takes the place of the RANDOM button while set, as STOP does during an animation. */
    replacesRandom?: RailItem;
    /** Mobile layout: a panel above the 3D viewer. */
    mobilePanel?: ReactNode;
    /** The 3D viewer shows the Hands ghost setting instead of the usual one. */
    handsOn?: boolean;
}

/** Default export of `modules/features/<name>/panel/index.tsx`. */
export interface PanelFeature {
    /**
     * Hook for the control page: a command rail button and the window it toggles.
     * Runs on every render of the page, also while the robot is disconnected or loading.
     */
    useWindow: (page: ControlPage) => FeatureWindow;
}

// A missing feature folder is simply not in the build. Core never imports a feature any other way.
const FEATURES = Object.values(import.meta.glob<PanelFeature>(
    '../../../modules/features/*/panel/index.tsx',
    { eager: true, import: 'default' },
));

export function useFeatureWindows(page: ControlPage) {
    return FEATURES.map((feature) => feature.useWindow(page));
}

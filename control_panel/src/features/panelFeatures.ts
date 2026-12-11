/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import type { RailItem } from '../Components/ControlPage/CommandRail.tsx';

/** Default export of `modules/features/<name>/panel/index.tsx`. */
export interface PanelFeature {
    /**
     * Hook for the control page: a command rail button and the window it toggles.
     * Runs on every render of the page, also while the robot is disconnected or loading.
     */
    useWindow: () => { railItem: RailItem; window: ReactNode };
}

// A missing feature folder is simply not in the build. Core never imports a feature any other way.
const FEATURES = Object.values(import.meta.glob<PanelFeature>(
    '../../../modules/features/*/panel/index.tsx',
    { eager: true, import: 'default' },
));

export function useFeatureWindows() {
    return FEATURES.map((feature) => feature.useWindow());
}

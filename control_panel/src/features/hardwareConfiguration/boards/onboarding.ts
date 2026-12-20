/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { listBoards, type HardwareDoc } from './boardsModel.ts';

export const ONBOARDING_SEEN_KEY = 'lucy.firstSetupShown';

export interface OnboardingState {
    hardwareBackend: boolean;
    loaded: boolean;
    doc: HardwareDoc | null;
    activeName: string;
    flashedName: string;
    alreadyShown: boolean;
}

export function hasGuidedBoards(doc: HardwareDoc | null): boolean {
    return doc !== null && listBoards(doc).length > 0;
}

export function needsFirstSetup(state: OnboardingState): boolean {
    if (!state.hardwareBackend || !state.loaded || state.alreadyShown) return false;
    if (!hasGuidedBoards(state.doc)) return false;
    return state.flashedName === '' || state.flashedName !== state.activeName;
}

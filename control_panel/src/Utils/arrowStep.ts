/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const ARROW_STEP_SETTING = 'arrowStepDegrees';
export const DEFAULT_ARROW_STEP = 0.1;
export const MAX_ARROW_STEP = 5;

export function storedArrowStep(): number {
    const degrees = Number(localStorage.getItem(ARROW_STEP_SETTING));
    return degrees >= DEFAULT_ARROW_STEP && degrees <= MAX_ARROW_STEP ? degrees : DEFAULT_ARROW_STEP;
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { TourDialog } from './TourDialog.tsx';
import { useControlTour, type ControlTourState } from './useControlTour.ts';

export function ControlTour(state: ControlTourState) {
    const { isOpen, step, content, position, next, close } = useControlTour(state);
    return isOpen && !state.isPaused ? <TourDialog step={step} content={content} position={position} onNext={next} onClose={close} /> : null;
}

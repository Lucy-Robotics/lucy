/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext } from 'react';
import { MotorOverheatContext } from '../contexts/MotorOverheatContext';
import { storedVisibility } from './storedVisibility';

const liveDrag = storedVisibility('liveDrag', false);

export const setLiveDrag = liveDrag.set;
export const useLiveDrag = liveDrag.useValue;

export function useIsSentLive(jointName: string | undefined): boolean {
    const isLive = useLiveDrag();
    const tripped = useContext(MotorOverheatContext)?.trippedJoints;
    return isLive && !(jointName !== undefined && tripped?.has(jointName));
}

/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { storedVisibility } from './storedVisibility';

const showDegrees = storedVisibility('showDegreesEnabled');

export const setShowDegrees = showDegrees.set;
export const useShowDegrees = showDegrees.useValue;

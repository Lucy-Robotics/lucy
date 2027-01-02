/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { storedVisibility } from './storedVisibility';

const ghostVisibility = storedVisibility('ghostVisible');

export const setGhostVisible = ghostVisibility.set;
export const useGhostVisible = ghostVisibility.useValue;

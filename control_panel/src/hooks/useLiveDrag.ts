/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { storedVisibility } from './storedVisibility';

const liveDrag = storedVisibility('liveDrag', false);

export const setLiveDrag = liveDrag.set;
export const useLiveDrag = liveDrag.useValue;

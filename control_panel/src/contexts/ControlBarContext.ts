/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createContext, type ReactNode } from 'react';

export const ControlBarContext = createContext<{ alerts: ReactNode; button: ReactNode } | null>(null);

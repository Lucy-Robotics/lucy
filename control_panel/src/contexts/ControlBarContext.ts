/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createContext, type ReactNode } from 'react';

export const ControlBarContext = createContext<{ robotName: string; alerts: ReactNode; button: ReactNode } | null>(null);

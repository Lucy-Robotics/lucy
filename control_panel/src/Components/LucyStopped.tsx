/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { LucyLoader } from './LucyLoader.tsx';

export const LucyStopped = () => (
    <LucyLoader title="LUCY IS STOPPED" detail="Run lucy in a terminal to start it again." showSpinner={false} />
);

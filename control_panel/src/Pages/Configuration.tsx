/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RosConnectionGate } from '../Components/RosConnectionGate.tsx';
import ConfigurationTabs from '../features/hardwareConfiguration/ConfigurationTabs.tsx';

const Configuration = () => (
    <RosConnectionGate>
        <ConfigurationTabs />
    </RosConnectionGate>
);

export default Configuration;

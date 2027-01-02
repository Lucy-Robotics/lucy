/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button } from 'antd';
import { backendLabel, type InstallableBackend } from '../../Utils/backendSwitchMenu.ts';

export const InstallLabel = ({ backend, size, onInstall }: InstallableBackend) => (
    <span className="install-label">
        {backendLabel(backend)}
        <span className="module-size">{size}</span>
        <Button size="small" aria-label={`Install ${backendLabel(backend)}`} onClick={onInstall}>Install</Button>
    </span>
);

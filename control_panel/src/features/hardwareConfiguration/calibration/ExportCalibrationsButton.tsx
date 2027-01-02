/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import { Button } from 'antd';
import { downloadTextFile } from '../../../Utils/downloadTextFile.ts';
import { logger } from '../../../Utils/logger.utils.ts';
import { calibrationsFile, readSavedCalibrations, type SavedCalibrations } from './savedCalibrations.ts';

export const ExportCalibrationsButton: React.FC<{ read?: () => Promise<SavedCalibrations> }> = ({
    read = readSavedCalibrations,
}) => {
    const [saved, setSaved] = useState<SavedCalibrations | null>(null);

    useEffect(() => {
        let shown = true;
        read()
            .then((calibrations) => { if (shown) setSaved(calibrations); })
            .catch((error) => logger(`calibrations not read: ${error}`));
        return () => { shown = false; };
    }, [read]);

    if (!saved || Object.keys(saved.arms).length === 0) return null;
    return (
        <Button onClick={() => downloadTextFile('lucy-calibrations.json', 'application/json', calibrationsFile(saved))}>
            Export calibrations
        </Button>
    );
};

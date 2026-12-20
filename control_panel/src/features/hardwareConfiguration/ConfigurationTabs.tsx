/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext, useEffect, useState } from 'react';
import { Grid, Tabs } from 'antd';
import { LucyLoader } from '../../Components/LucyLoader.tsx';
import { getScreenPadding } from '../../Constants/theme.ts';
import { HeaderHeightContext } from '../../contexts/HeaderHeightContext.ts';
import './configurationTabs.css';
import { HardwareConfigHandler } from '../../Services/ros/handlers/HardwareConfig.handler.ts';
import { RosBridgeService } from '../../Services/ros/ros.service.ts';
import { useActiveHardwareRos } from '../../contexts/ActiveHardwareRosContext.tsx';
import { calibrationTeaser } from './calibration/calibrationTeaser.ts';
import { CalibrationTeaserPage } from './calibration/CalibrationTeaserPage.tsx';
import { CalibrationWizard } from './calibration/CalibrationWizard.tsx';
import { isSimulatedArm } from './calibration/simulatedArm.ts';
import { useCalibrationSession } from './calibration/useCalibrationSession.ts';
import type { HardwareDoc } from './boards/boardsModel.ts';
import { BoardsTab } from './boards/BoardsTab.tsx';
import { hasGuidedBoards } from './boards/onboarding.ts';
import ConfigurationPage from './ConfigurationPage.tsx';
import { OffsetTrimTab } from './offsets/OffsetTrimTab.tsx';

/** The robot package wired on the config services, or '' until they answer. */
function useRobotPackage(): string {
    const [robotPackage, setRobotPackage] = useState('');
    useEffect(() => {
        const load = (connected: boolean) => {
            if (!connected) return;
            HardwareConfigHandler.getConfig('')
                .then((config) => setRobotPackage(config.robot_package))
                .catch(() => setRobotPackage(''));
        };
        const service = RosBridgeService.getInstance();
        load(service.isConnected);
        return service.onStatusChange((status) => load(status === 'connected'));
    }, []);
    return robotPackage;
}

const CALIBRATION_WAIT_MS = 4000;

/** The Calibrate tab leads: the wizard on real hardware, the teaser page otherwise. */
const ConfigurationTabs = () => {
    const robotPackage = useRobotPackage();
    const session = useCalibrationSession(robotPackage);
    const [tab, setTab] = useState('calibrate');
    const [noCalibrationNode, setNoCalibrationNode] = useState(false);
    useEffect(() => {
        const timer = window.setTimeout(() => setNoCalibrationNode(true), CALIBRATION_WAIT_MS);
        return () => window.clearTimeout(timer);
    }, []);
    const headerHeight = useContext(HeaderHeightContext);
    const screenPadding = getScreenPadding(Grid.useBreakpoint());
    const { servoControlAvailable, activeHardwareDoc } = useActiveHardwareRos();

    if (session.supported === null) {
        if (noCalibrationNode) return <ConfigurationPage />;
        return (
            <LucyLoader
                label="LOADING ROBOT CONFIGURATION"
                detail="Checking what your robot supports."
            />
        );
    }

    const withoutRealHardware = !servoControlAvailable || isSimulatedArm(session.status);
    const guidedSetup = hasGuidedBoards(activeHardwareDoc as HardwareDoc | null);
    const teaser = calibrationTeaser(robotPackage, session.supported, withoutRealHardware, guidedSetup);
    const wizard = <CalibrationWizard session={session} />;

    return (
        <Tabs
            className={tab === 'calibrate' || tab === 'offsets' ? 'lucy-config-tabs lucy-config-tabs--fill' : 'lucy-config-tabs'}
            // The viewport under the header, minus the page's own top and bottom margin
            // (same `screenPadding * 2` the control page subtracts for the same reason).
            style={{ height: `calc(100dvh - ${headerHeight}px - ${screenPadding * 2}px)` }}
            activeKey={tab}
            onChange={setTab}
            destroyInactiveTabPane
            items={[
                {
                    key: 'calibrate',
                    label: 'Calibrate',
                    children: teaser ? (
                        <CalibrationTeaserPage
                            teaser={teaser}
                            onManualConfiguration={() => setTab('yaml')}
                            onStartSetup={() => setTab('boards')}
                        />
                    ) : (
                        wizard
                    ),
                },
                { key: 'offsets', label: 'Offsets', children: <OffsetTrimTab /> },
                { key: 'boards', label: 'Boards', children: <BoardsTab /> },
                { key: 'yaml', label: 'Manual Configuration', children: <ConfigurationPage /> },
            ]}
        />
    );
};

export default ConfigurationTabs;

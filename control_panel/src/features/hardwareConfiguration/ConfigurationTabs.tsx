/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Grid, Tabs } from 'antd';
import { getScreenPadding } from '../../Constants/theme.ts';
import { HeaderHeightContext } from '../../contexts/HeaderHeightContext.ts';
import './configurationTabs.css';
import { HardwareConfigHandler } from '../../Services/ros/handlers/HardwareConfig.handler.ts';
import { RosService } from '../../Services/ros/ros.service.ts';
import { useActiveHardwareRos } from '../../contexts/ActiveHardwareRosContext.tsx';
import { useRobotInstancesContext } from '../../contexts/RobotInstancesContext.tsx';
import { robotTemplateOf } from '../../Services/lucyd/instances.ts';
import { moduleNames, robotLabel } from '../../Utils/robotPackages.ts';
import { calibrationTeaser } from './calibration/calibrationTeaser.ts';
import { CalibrationTeaserPage } from './calibration/CalibrationTeaserPage.tsx';
import { CalibrationWizard } from './calibration/CalibrationWizard.tsx';
import { isSimulatedArm } from './calibration/simulatedArm.ts';
import { useCalibrationSession } from './calibration/useCalibrationSession.ts';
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
        const service = RosService.getInstance();
        load(service.isConnected);
        return service.onStatusChange((status) => load(status === 'connected'));
    }, []);
    return robotPackage;
}

/** lucyd runs the robot without `hardware.robot@`, which every real robot needs. */
function useIsSimulated(): boolean {
    const { modules, selected } = useRobotInstancesContext();
    if (!selected || !robotTemplateOf(modules, selected)) return false;
    const real = modules.flatMap(({ units }) => units).find(({ name }) => name === `hardware.robot@${selected}`);
    return !real || (real.state === 'inactive' && !real.job);
}

/** The Calibrate tab leads: the wizard on real hardware, the teaser page otherwise. */
const ConfigurationTabs = () => {
    const robotPackage = useRobotPackage();
    const session = useCalibrationSession(robotPackage);
    const [tab, setTab] = useState('calibrate');
    const isSimulated = useIsSimulated();
    const [askedToCalibrate, setAskedToCalibrate] = useState(Boolean(useLocation().state?.calibrate));
    const headerHeight = useContext(HeaderHeightContext);
    const screenPadding = getScreenPadding(Grid.useBreakpoint());
    const { mockHardware } = useActiveHardwareRos();
    const { modules } = useRobotInstancesContext();

    if (session.supported === null) {
        const teaser = askedToCalibrate && isSimulated && calibrationTeaser(robotLabel(robotPackage, moduleNames(modules)), true, true);
        return teaser
            ? <CalibrationTeaserPage teaser={teaser} onManualConfiguration={() => setAskedToCalibrate(false)} />
            : <ConfigurationPage />;
    }

    const withoutRealHardware = mockHardware || isSimulatedArm(session.status);
    const teaser = calibrationTeaser(robotLabel(robotPackage, moduleNames(modules)), session.supported, withoutRealHardware);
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
                        <CalibrationTeaserPage teaser={teaser} onManualConfiguration={() => setTab('yaml')} />
                    ) : (
                        wizard
                    ),
                },
                { key: 'offsets', label: 'Offsets', children: <OffsetTrimTab /> },
                { key: 'yaml', label: 'Manual Configuration', children: <ConfigurationPage /> },
            ]}
        />
    );
};

export default ConfigurationTabs;

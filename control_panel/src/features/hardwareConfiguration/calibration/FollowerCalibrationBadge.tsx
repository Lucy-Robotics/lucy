/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, Popconfirm, Tooltip, message } from 'antd';
import { ROUTES } from '../../../Constants/routes.ts';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { startConfigurePipeline } from '../../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { bootRoute, readableError, type HardwareIdentity } from './calibrationModel.ts';
import { portLost } from './calibrationGate.ts';
import { FindFollowerModal } from './FindFollowerModal.tsx';

async function applyFromArm(robotPackage: string): Promise<void> {
    const read = await CalibrationHandler.command('from_arm');
    if (!read.success || !read.status?.preset) throw new Error(read.message || read.error);
    const done = await HardwareConfigHandler.activateConfig(read.status.preset, robotPackage);
    if (!done.success) throw new Error(done.message || 'Could not activate the preset.');
    const result = await startConfigurePipeline({
        robot_package: robotPackage,
        mapping_file: '',
        boards_to_flash: [],
        dry_run: false,
        build_only: false,
    }).promise;
    if (!result.success) throw new Error(result.errors.map(readableError).join(' ') || result.message);
}

export const FollowerCalibrationBadge: React.FC<{ robotPackage: string }> = ({ robotPackage }) => {
    const { isConnected } = useRosConnection();
    const navigate = useNavigate();
    const [identity, setIdentity] = useState<HardwareIdentity | null>(null);
    const [applying, setApplying] = useState(false);
    const [phase, setPhase] = useState('');
    const [finding, setFinding] = useState(false);
    const [failure, setFailure] = useState('');

    const check = useCallback(
        () => CalibrationHandler.identity().then(setIdentity, () => setIdentity(null)),
        [],
    );
    useEffect(() => {
        if (!isConnected) return;
        const unsubscribe = CalibrationHandler.subscribeStatus((status) => {
            setPhase(status.phase);
            setIdentity(status.identity);
        });
        return () => {
            unsubscribe();
            setIdentity(null);
        };
    }, [isConnected]);

    const apply = async () => {
        setApplying(true);
        setFailure('');
        try {
            await applyFromArm(robotPackage);
            message.success('Calibration from the robot applied.');
        } catch (e) {
            setFailure(e instanceof Error ? e.message : String(e));
        } finally {
            setApplying(false);
            void check();
        }
    };

    const recalibrate = (
        <Button size="small" type="link" onClick={() => navigate(ROUTES.robotConfiguration)}>
            Calibrate
        </Button>
    );
    if (!isConnected || !identity || bootRoute(identity) !== 'wizard') return null;
    if (phase === 'recovery') {
        return (
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                Calibration interrupted
                <Button size="small" type="link" onClick={() => navigate(ROUTES.robotConfiguration)}>
                    Resume or restore
                </Button>
            </div>
        );
    }
    if (identity.state === 'offsets_differ') {
        return (
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                New calibration found on the robot
                <Popconfirm
                    title="Trust the calibration stored on the robot?"
                    description="Lucy takes its offsets and joint limits as lerobot-calibrate left them, then restarts the hardware."
                    okText="Apply"
                    onConfirm={apply}
                >
                    <Button size="small" type="link" loading={applying}>Apply</Button>
                </Popconfirm>
                {recalibrate}
                {failure && <div data-testid="follower-calibration-failure">Not applied: {failure}</div>}
            </div>
        );
    }
    if (identity.state === 'ambiguous') {
        return (
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                Several arms plugged in
                <Button size="small" type="link" onClick={() => setFinding(true)}>
                    Find the follower
                </Button>
                <FindFollowerModal open={finding} onClose={() => setFinding(false)} />
            </div>
        );
    }
    if (portLost(identity)) {
        return (
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                {identity.message || 'Follower not connected'}
                <Button size="small" type="link" onClick={() => setFinding(true)}>
                    Find port
                </Button>
                <FindFollowerModal open={finding} onClose={() => setFinding(false)} />
            </div>
        );
    }
    if (identity.state !== 'no_binding') {
        return (
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                {identity.message || 'Follower not connected'}
                <Button size="small" type="link" onClick={() => navigate(ROUTES.robotConfiguration)}>
                    Open
                </Button>
            </div>
        );
    }
    return (
        <Tooltip title={identity.message}>
            <div className="chamfer-box no-servo-power" role="alert" data-testid="follower-calibration-badge">
                Follower not calibrated
                {recalibrate}
            </div>
        </Tooltip>
    );
};

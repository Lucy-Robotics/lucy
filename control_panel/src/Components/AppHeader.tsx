/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState, useRef } from 'react';
import { Button, Tooltip, Typography, Grid } from 'antd';
import { SettingOutlined, ReadOutlined, ExportOutlined, UserOutlined } from '@ant-design/icons';
import { useRosConnection } from '../hooks/useRosConnection.hook';
import { useHeld } from '../hooks/useSwitchHold';
import { useIsSwitchHeld } from '../contexts/SwitchHoldContext';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext';
import { RosService } from '../Services/ros/ros.service';
import { ConnectedClientsHandler } from '../Services/ros/handlers/ConnectedClients.handler';
import {
    fonts,
} from '../Constants/theme';
import { SettingsModal, isAutoConnectEnabled } from './SettingsModal';
import { StopLucyButton } from './StopLucyButton.tsx';

const { Text } = Typography;
const { useBreakpoint } = Grid;

export const AppHeader: React.FC = () => {
    const { connectionStatus, isConnected, connect } = useRosConnection();
    const { isAsking: isAskingLucyd } = useRobotInstancesContext();
    const [countState, setCountState] = useState<number>(0);
    const [isSettingsModalVisible, setIsSettingsModalVisible] = useState(false);
    const connectionStatusRef = useRef(connectionStatus);
    const screens = useBreakpoint();
    const isMobile = !screens.lg;

    useEffect(() => {
        connectionStatusRef.current = connectionStatus;
    }, [connectionStatus]);

    useEffect(() => {
        const handler = new ConnectedClientsHandler((count: number) => {
            setCountState(count);
        });
        return () => {
            handler.unsubscribe();
        };
    }, []);

    useEffect(() => {
        // lucyd names the robot's own bridge: dialling the default one first would drop it a moment later.
        if (isAskingLucyd) return;
        let timer: ReturnType<typeof setInterval> | null = null;

        const checkAutoConnect = () => {
            if (isAutoConnectEnabled() && connectionStatusRef.current === 'disconnected') {
                // Live target, not a render snapshot: during an instance switch the render
                // still holds the previous URL and would supersede the probe in flight.
                // A retry never persists, so an instance URL cannot become the default.
                connect(RosService.getInstance().currentUrl, { persist: false }).catch(() => { });
            }
        };

        checkAutoConnect();
        timer = setInterval(checkAutoConnect, 1000);

        const handleAutoConnectChange = () => {
            if (isAutoConnectEnabled()) {
                checkAutoConnect();
            }
        };

        window.addEventListener('autoConnectChanged', handleAutoConnectChange);

        return () => {
            if (timer) clearInterval(timer);
            window.removeEventListener('autoConnectChanged', handleAutoConnectChange);
        };
    }, [connect, isAskingLucyd]);

    const shown = useHeld({ isConnected, count: countState }, useIsSwitchHeld());
    // Always drawn, a dash as wide as a digit: the buttons beside it must not move once the count is known.
    const isCountKnown = shown.isConnected && shown.count > 0;
    const bridgeColor = !isCountKnown ? 'var(--color-text-muted)' : shown.count > 1 ? 'var(--color-status-warning)' : 'var(--color-highlight)';

    const statusStyle: React.CSSProperties = {
        display: 'inline-flex',
        alignItems: 'center',
        gap: 8,
        padding: isMobile ? '0 8px' : '0 12px',
        flexShrink: 0,
        whiteSpace: 'nowrap',
    };

    const statusFrame = (color: string) =>
        ({ ...statusStyle, '--frame': `color-mix(in srgb, ${color} 45%, transparent)`, '--status-color': color }) as React.CSSProperties;

    const statusIndicators = (
        <Tooltip title="Number of connected clients to the ROS Bridge.">
            <div style={statusFrame(bridgeColor)} className="header-status-box">
                <Text
                    style={{
                        color: bridgeColor,
                        fontFamily: fonts.mono,
                        fontSize: 11,
                        letterSpacing: '0.5px',
                        lineHeight: 1,
                    }}
                >
                    <UserOutlined style={{ marginRight: 4 }} />{isCountKnown ? shown.count : '–'}
                </Text>
            </div>
        </Tooltip>
    );

    const documentationButton = (
        <Tooltip title={<>Access our external documentation</>}>
            <Button
                className="nav-item-btn"
                icon={isMobile ? <ReadOutlined /> : undefined}
                onClick={() => window.open('https://docs.lucy-robotics.com/share/p1x9ikjkhf/p/public-documentation-EExgMX2REV', '_blank')}
            >
                {!isMobile && <>Documentation <ExportOutlined /></>}
            </Button>
        </Tooltip>
    );

    const headerActions = (
        <>
            <Tooltip title="Settings">
                <Button
                    className="nav-item-btn"
                    icon={<SettingOutlined />}
                    onClick={() => setIsSettingsModalVisible(true)}
                />
            </Tooltip>
            <SettingsModal
                visible={isSettingsModalVisible}
                onClose={() => setIsSettingsModalVisible(false)}
            />
            <StopLucyButton isConnected={isConnected} />
        </>
    );

    return (
        <div
            style={{
                display: 'flex',
                justifyContent: 'flex-end',
                alignItems: 'center',
                width: '100%',
                gap: isMobile ? 8 : 12,
            }}
        >
            {documentationButton}
            {statusIndicators}
            {headerActions}
        </div>
    );
};

export default AppHeader;

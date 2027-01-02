/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { lazy, Suspense, useState } from 'react';
import { Button, Grid, Space, Spin } from 'antd';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { MovableModal } from '@panel/Components/MovableModal.tsx';
import { CONTROL_OFF_HINT, ReadOnlyTag } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { useCloseOnRosDisconnect } from '@panel/hooks/useCloseOnRosDisconnect.ts';
import { UI_ACCENT_GREEN, UI_BORDER_DIM, UI_GRADIENT_MODAL_HEADER } from '@panel/Constants/uiTheme.ts';
import { HandOutlined } from './HandIcon.tsx';
import { TeleopGhostSwitch } from './TeleopGhostSwitch.tsx';

const MediapipeHandTracker = lazy(() => import('./MediapipeHandTracker.tsx'));

const spinner = <Spin size="large" style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }} />;

function useWindow({ isSending, moveJointFraction }: ControlPage) {
    const [isWebcamActive, setIsWebcamActive] = useState(false);
    const [webcamAspectRatio, setWebcamAspectRatio] = useState<number | null>(null);
    const isMobile = !Grid.useBreakpoint().md;
    useCloseOnRosDisconnect(isWebcamActive, () => setIsWebcamActive(false));

    // Control Robot OFF publishes nothing, so the hand moves nothing.
    const readOnlyReason = isSending ? undefined : CONTROL_OFF_HINT;

    return {
        railItem: {
            key: 'hands',
            icon: <HandOutlined />,
            label: `Hands: the robot follows your hand through the camera${isSending ? '' : ` (${CONTROL_OFF_HINT})`}`,
            caption: 'HANDS',
            onClick: () => setIsWebcamActive(v => !v),
            active: isWebcamActive,
        },
        handsOn: isWebcamActive,
        mobilePanel: isMobile && isWebcamActive && (
            <div
                className="chamfer-box"
                style={{
                    position: 'relative',
                    width: '100%',
                    height: '33.333vh',
                    marginBottom: 12,
                    flexShrink: 0,
                    '--chamfer': '12px',
                } as React.CSSProperties}
            >
                <div
                    style={{
                        height: 36,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        padding: '0 8px',
                        background: UI_GRADIENT_MODAL_HEADER,
                        borderBottom: `1px solid ${UI_BORDER_DIM}`,
                    }}
                >
                    <Space size={8} align="center">
                        <span style={{ color: UI_ACCENT_GREEN, fontFamily: 'monospace', fontSize: 12 }}>
                            WEBCAM
                        </span>
                        <ReadOnlyTag reason={readOnlyReason} />
                        <TeleopGhostSwitch />
                    </Space>
                    <Button size="small" danger onClick={() => setIsWebcamActive(false)}>
                        X
                    </Button>
                </div>
                <Suspense fallback={spinner}>
                    <MediapipeHandTracker moveRobotIndex={moveJointFraction} />
                </Suspense>
            </div>
        ),
        window: !isMobile && (
            <MovableModal
                modalName="WEBCAM"
                header={<><ReadOnlyTag reason={readOnlyReason} /><TeleopGhostSwitch /></>}
                isVisible={isWebcamActive}
                onClose={() => setIsWebcamActive(false)}
                initialPosition={{ x: 400, y: 150 }}
                initialSize={{ w: 480, h: 400 }}
                contentPadding={0}
                contentAspectRatio={webcamAspectRatio}
            >
                {isWebcamActive && (
                    <Suspense fallback={spinner}>
                        <MediapipeHandTracker
                            moveRobotIndex={moveJointFraction}
                            onAspectRatioChange={setWebcamAspectRatio} />
                    </Suspense>
                )}
            </MovableModal>
        ),
    };
}

export default { useWindow } satisfies PanelModule;

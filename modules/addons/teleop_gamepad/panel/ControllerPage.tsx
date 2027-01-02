/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext, useEffect, useRef, type CSSProperties } from 'react';
import { Button, Typography } from 'antd';
import { CloseOutlined } from '@ant-design/icons';
import { ControlBarContext } from '@panel/contexts/ControlBarContext.ts';
import { OnScreenControls, type OnScreenControlsProps } from './OnScreenControls.tsx';
import { useMedia } from './useMedia.ts';
import { usePageVisible } from './usePageVisible.ts';

const ABOVE_THE_WINDOWS = 1050;
const SIDEWAYS: CSSProperties = { width: '100cqh', height: '100cqw', transformOrigin: 'top left', transform: 'translateX(100cqw) rotate(90deg)' };

type Turning = ScreenOrientation & { lock?: (orientation: 'landscape') => Promise<void> };

export async function fillTheScreen() {
    if (document.fullscreenElement) return;
    await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
    await (screen.orientation as Turning).lock?.('landscape');
}

function useAwake() {
    const awake = usePageVisible();
    useEffect(() => {
        if (!awake) return;
        const lock = navigator.wakeLock?.request('screen').catch(() => null);
        return () => { void lock?.then((granted) => granted?.release()); };
    }, [awake]);
}

interface ControllerPageProps extends Omit<OnScreenControlsProps, 'status'> {
    status: OnScreenControlsProps['status'] | null;
    onClose: () => void;
}

export function ControllerPage({ status, onClose, ...pad }: ControllerPageProps) {
    const sideways = useMedia('(orientation: portrait)');
    const controlBar = useContext(ControlBarContext);
    const isFilled = useRef(false);
    useAwake();
    useEffect(() => () => { if (document.fullscreenElement) void document.exitFullscreen(); }, []);

    const fillOnce = () => {
        if (isFilled.current) return;
        isFilled.current = true;
        fillTheScreen().catch(() => {});
    };
    const bar = (
        <>
            {controlBar}
            <Button aria-label="Back to the panel" icon={<CloseOutlined />} style={{ flex: '0 0 44px', height: 44 }} onClick={onClose} />
        </>
    );

    return (
        <div
            role="dialog"
            aria-modal
            aria-label="On-screen gamepad"
            onClick={fillOnce}
            onPointerUp={fillOnce}
            style={{
                position: 'fixed',
                inset: 0,
                zIndex: ABOVE_THE_WINDOWS,
                boxSizing: 'border-box',
                padding: ['top', 'right', 'bottom', 'left'].map((side) => `max(8px, env(safe-area-inset-${side}))`).join(' '),
                background: 'var(--color-bg)',
                touchAction: 'none',
                overscrollBehavior: 'none',
            }}
        >
            <div style={{ width: '100%', height: '100%', containerType: 'size' }}>
                <div style={sideways ? SIDEWAYS : { width: '100%', height: '100%' }}>
                    {status?.actions.length
                        ? <OnScreenControls {...pad} status={status} sideways={sideways} bar={bar} />
                        : (
                            <div style={{ height: '100%', display: 'grid', placeContent: 'center', justifyItems: 'center', gap: 16 }}>
                                <Typography.Text>{status ? 'This robot has no gamepad controls' : 'No robot answers'}</Typography.Text>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>{bar}</div>
                            </div>
                        )}
                </div>
            </div>
        </div>
    );
}

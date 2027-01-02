/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext, useEffect, useRef, useState, type CSSProperties } from 'react';
import { Button, Typography } from 'antd';
import { CloseOutlined, RotateRightOutlined } from '@ant-design/icons';
import { ControlBarContext } from '@panel/contexts/ControlBarContext.ts';
import { BAR_BUTTON, OnScreenControls, type OnScreenControlsProps } from './OnScreenControls.tsx';
import { useMedia } from './useMedia.ts';
import { usePageVisible } from './usePageVisible.ts';
import type { Turn } from './useTouches.ts';

const ABOVE_THE_WINDOWS = 1050;
const PORTRAIT = '(orientation: portrait)';
const TURNED: CSSProperties = { width: '100cqh', height: '100cqw', transformOrigin: 'top left' };
const LAID: Record<Turn, CSSProperties> = {
    0: { width: '100%', height: '100%' },
    90: { ...TURNED, transform: 'translateX(100cqw) rotate(90deg)' },
    [-90]: { ...TURNED, transform: 'translateY(100cqh) rotate(-90deg)' },
};

type Layout = 'landscape' | 'portrait';
type Lockable = ScreenOrientation & { lock: (orientation: Layout) => Promise<void> };

let filling: Promise<void> | null = null;

async function requestFullscreen() {
    if (!document.fullscreenElement) await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
}

export function fillTheScreen() {
    filling ??= requestFullscreen().finally(() => { filling = null; });
    return filling;
}

async function turnTheScreen(layout: Layout) {
    await fillTheScreen();
    await (screen.orientation as Lockable).lock(layout);
    return window.matchMedia(PORTRAIT).matches === (layout === 'portrait');
}

function useLayout() {
    const isUpright = useMedia(PORTRAIT);
    const [drawnFor, setDrawnFor] = useState<boolean | null>(null);
    const [turns, setTurns] = useState(0);
    const isTurned = drawnFor === isUpright;
    const layout: Layout = isUpright !== isTurned ? 'portrait' : 'landscape';
    const other: Layout = layout === 'portrait' ? 'landscape' : 'portrait';

    const turn = () => {
        setTurns((count) => count + 1);
        if (isTurned) return setDrawnFor(null);
        turnTheScreen(other).catch(() => false).then((done) => { if (!done) setDrawnFor(isUpright); });
    };
    useEffect(() => { setDrawnFor((upright) => (upright === isUpright ? upright : null)); }, [isUpright]);
    return { layout, other, turns, turn, turned: (isTurned ? (isUpright ? 90 : -90) : 0) as Turn };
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
    const bar = useContext(ControlBarContext);
    const { layout, other, turns, turn, turned } = useLayout();
    const isFilled = useRef(false);
    useAwake();
    useEffect(() => () => { if (document.fullscreenElement) void document.exitFullscreen(); }, []);

    const fillOnce = () => {
        if (isFilled.current) return;
        isFilled.current = true;
        fillTheScreen().catch(() => {});
    };
    const buttons = (
        <>
            <Button aria-label={`Turn to ${other}`} title={`Turn to ${other}`} icon={<RotateRightOutlined />} style={BAR_BUTTON} onClick={turn} />
            <Button
                aria-label="Back to the panel"
                icon={<CloseOutlined />}
                style={BAR_BUTTON}
                onPointerUp={(event) => event.stopPropagation()}
                onClick={(event) => { event.stopPropagation(); onClose(); }}
            />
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
                <div style={LAID[turned]}>
                    {status?.actions.length
                        ? <OnScreenControls key={turns} {...pad} status={status} layout={layout === 'portrait' ? 'tall' : 'wide'} turned={turned} buttons={buttons} alerts={bar?.alerts} controlButton={bar?.button} />
                        : (
                            <div style={{ height: '100%', display: 'grid', placeContent: 'center', justifyItems: 'center', gap: 16 }}>
                                <Typography.Text>{status ? 'This robot has no gamepad controls' : 'No robot answers'}</Typography.Text>
                                {bar?.alerts}
                                <div style={{ display: 'flex', gap: 8 }}>{buttons}</div>
                            </div>
                        )}
                </div>
            </div>
        </div>
    );
}

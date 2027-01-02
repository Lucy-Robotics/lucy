/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { Button, Slider, Tooltip, Typography } from 'antd';
import { TOOLTIP_Z_INDEX } from './tooltip.ts';
import { vibrate } from './useBrowserGamepad.ts';
import { usePageVisible } from './usePageVisible.ts';

const { Text } = Typography;
const REPEAT_MS = 500;

export function VibrationTest({ ready }: { ready: boolean }) {
    const [isOn, setIsOn] = useState(false);
    const [strength, setStrength] = useState(50);
    const vibrating = usePageVisible() && isOn;
    if (isOn && !ready) setIsOn(false);

    useEffect(() => {
        if (!vibrating) return;
        const play = () => vibrate(strength / 100);
        play();
        const timer = setInterval(play, REPEAT_MS);
        return () => clearInterval(timer);
    }, [vibrating, strength]);
    useEffect(() => {
        if (!vibrating) return;
        const stop = () => vibrate(0);
        window.addEventListener('pagehide', stop);
        return () => {
            window.removeEventListener('pagehide', stop);
            stop();
        };
    }, [vibrating]);

    return (
        <Tooltip title={ready ? undefined : 'Press a button on the gamepad first'} zIndex={TOOLTIP_Z_INDEX}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, maxWidth: 400 }}>
                <Button type={isOn ? 'primary' : 'default'} style={{ width: 96 }} disabled={!ready} onClick={() => setIsOn(!isOn)}>
                    {isOn ? 'Stop' : 'Vibrate'}
                </Button>
                <Slider
                    ariaLabelForHandle="Vibration strength"
                    style={{ flex: 1, margin: 0 }}
                    min={10}
                    step={10}
                    value={strength}
                    disabled={!ready}
                    onChange={setStrength}
                    tooltip={{ open: false }}
                />
                <Text type="secondary" style={{ width: 48, textAlign: 'right' }}>{strength} %</Text>
            </div>
        </Tooltip>
    );
}

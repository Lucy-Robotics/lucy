/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Typography } from 'antd';
import type { GamepadStatus } from './gamepadNode.ts';
import { OnScreenControls } from './OnScreenControls.tsx';
import { phoneAddress } from './phoneAddress.ts';
import { PhoneLayer } from './PhoneLayer.tsx';
import { useMedia } from './useMedia.ts';
import { usePageVisible } from './usePageVisible.ts';

export function OnScreenGamepad({ status, isSending, onClose }: { status: GamepadStatus; isSending: boolean; onClose: () => void }) {
    const touch = useMedia('(pointer: coarse)');
    const pageVisible = usePageVisible();
    const live = isSending && status.enabled && pageVisible;
    const shared = { status, controls: status.controls, isSending, live };

    if (touch) {
        return <PhoneLayer awake={pageVisible}><OnScreenControls key={String(live)} {...shared} onClose={onClose} /></PhoneLayer>;
    }
    const address = phoneAddress(window.location);
    return (
        <>
            <Typography.Text type="secondary">
                {address ? `Better on a phone: open ${address}` : 'Better on a phone.'}
            </Typography.Text>
            <OnScreenControls key={String(live)} {...shared} />
        </>
    );
}

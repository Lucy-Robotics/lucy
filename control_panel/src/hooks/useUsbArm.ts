/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { useTopic } from './useTopic.ts';

export const USB_ARM_TOPIC = '/lucy/hardware/usb_arm';
const DISMISSED_KEY = 'usbArmDismissed';

interface UsbArm {
    arm: 'follower' | 'unknown' | '';
    /** Changes each time an arm is plugged in. */
    plugged_at: number;
}

/** The arm plugged in by USB beside a simulated robot, until it is dismissed: the next plug shows it again. */
export function useUsbArm() {
    const [usb, setUsb] = useState<UsbArm | null>(null);
    const [dismissed, setDismissed] = useState(() => sessionStorage.getItem(DISMISSED_KEY));

    useTopic<{ data: string }>(USB_ARM_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setUsb(JSON.parse(msg.data) as UsbArm);
        } catch {
            setUsb(null);
        }
    }, { latched: true });

    const plug = String(usb?.plugged_at);
    return {
        arm: plug === dismissed ? '' : usb?.arm ?? '',
        dismiss: () => {
            sessionStorage.setItem(DISMISSED_KEY, plug);
            setDismissed(plug);
        },
    };
}

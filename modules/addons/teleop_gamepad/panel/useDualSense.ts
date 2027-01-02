/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import {
    BLUETOOTH_REPORT_ID, DUALSENSE_PRODUCT_IDS, effectsReport, SONY_VENDOR_ID, type Rgb,
} from './dualsenseReport.ts';

interface HidDevice {
    opened: boolean;
    productId: number;
    vendorId: number;
    collections: { outputReports?: { reportId?: number }[] }[];
    open(): Promise<void>;
    sendReport(reportId: number, data: Uint8Array): Promise<void>;
}

interface Hid {
    getDevices(): Promise<HidDevice[]>;
    requestDevice(options: { filters: { vendorId: number; productId: number }[] }): Promise<HidDevice[]>;
}

const hid = (): Hid | undefined => (navigator as unknown as { hid?: Hid }).hid;
const isDualSense = (device: HidDevice) =>
    device.vendorId === SONY_VENDOR_ID && DUALSENSE_PRODUCT_IDS.includes(device.productId);
const overBluetooth = (device: HidDevice) =>
    device.collections.some((collection) => collection.outputReports?.some((report) => report.reportId === BLUETOOTH_REPORT_ID));

/** Drives a DualSense light bar and R2 through WebHID; `connect` asks the browser for the pad once. */
export function useDualSense(colour: Rgb, stiffR2: boolean) {
    const [device, setDevice] = useState<HidDevice | null>(null);
    const sequence = useRef(0);

    useEffect(() => {
        hid()?.getDevices().then((devices) => setDevice(devices.find(isDualSense) ?? null)).catch(() => {});
    }, []);

    useEffect(() => {
        if (!device) return;
        const paint = async () => {
            if (!device.opened) await device.open();
            const { reportId, data } = effectsReport(colour, stiffR2, overBluetooth(device), sequence.current++);
            await device.sendReport(reportId, data);
        };
        paint().catch(() => setDevice(null));
    }, [device, colour, stiffR2]);

    const connect = useCallback(async () => {
        const picked = await hid()?.requestDevice({
            filters: DUALSENSE_PRODUCT_IDS.map((productId) => ({ vendorId: SONY_VENDOR_ID, productId })),
        });
        setDevice(picked?.find(isDualSense) ?? null);
    }, []);

    return { supported: !!hid(), connected: !!device, connect };
}

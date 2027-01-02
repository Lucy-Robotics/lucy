/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, useSyncExternalStore } from 'react';
import {
    BLUETOOTH_REPORT_ID, DUALSENSE_PRODUCT_IDS, effectsReport, SONY_VENDOR_ID, type Effects,
} from './dualsenseReport.ts';
import { readSensors, type DualSenseInput } from './sensorsReport.ts';

const CALIBRATION_REPORT_ID = 0x05;

export interface HidDevice extends EventTarget {
    opened: boolean;
    productId: number;
    vendorId: number;
    collections: { outputReports?: { reportId?: number }[] }[];
    open(): Promise<void>;
    sendReport(reportId: number, data: Uint8Array): Promise<void>;
    receiveFeatureReport(reportId: number): Promise<DataView>;
}

interface Hid extends EventTarget {
    getDevices(): Promise<HidDevice[]>;
    requestDevice(options: { filters: { vendorId: number; productId: number }[] }): Promise<HidDevice[]>;
}

const hid = (): Hid | undefined => (navigator as unknown as { hid?: Hid }).hid;
const isDualSense = (device: HidDevice) =>
    device.vendorId === SONY_VENDOR_ID && DUALSENSE_PRODUCT_IDS.includes(device.productId);
const overBluetooth = (device: HidDevice) =>
    device.collections.some((collection) => collection.outputReports?.some((report) => report.reportId === BLUETOOTH_REPORT_ID));

let current: HidDevice | null = null;
let opening: Promise<boolean> | null = null;
let sequence = 0;
const listeners = new Set<() => void>();

function setCurrent(device: HidDevice | null) {
    current = device;
    listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}

async function openFirst(devices: Promise<HidDevice[]>) {
    const found = (await devices).find(isDualSense) ?? null;
    if (found && !found.opened) await found.open();
    setCurrent(found);
}

function openDualSense(find: (api: Hid) => Promise<HidDevice[]>) {
    const api = hid();
    if (!api) return;
    opening ??= openFirst(find(api)).then(() => true, () => {
        setCurrent(null);
        return false;
    }).finally(() => { opening = null; });
    return opening;
}

const openGranted = () => openDualSense((api) => api.getDevices());
const connect = () => openDualSense((api) => api.requestDevice({
    filters: DUALSENSE_PRODUCT_IDS.map((productId) => ({ vendorId: SONY_VENDOR_ID, productId })),
}));

export function useDualSenseDevice() {
    const device = useSyncExternalStore(subscribe, () => current);
    useEffect(() => {
        openGranted();
        const api = hid();
        api?.addEventListener('connect', openGranted);
        api?.addEventListener('disconnect', openGranted);
        return () => {
            api?.removeEventListener('connect', openGranted);
            api?.removeEventListener('disconnect', openGranted);
        };
    }, []);
    return { supported: !!hid(), device, connect };
}

export function sendEffects(device: HidDevice, effects: Effects) {
    const { reportId, data } = effectsReport(effects, overBluetooth(device), sequence++);
    device.sendReport(reportId, data).catch(() => { if (current === device) setCurrent(null); });
}

export function useDualSenseSensors(device: HidDevice): DualSenseInput | null {
    const [input, setInput] = useState<DualSenseInput | null>(null);

    useEffect(() => {
        let frame = 0;
        let latest: DualSenseInput | null = null;
        const read = (event: Event) => {
            const { reportId, data } = event as Event & { reportId: number; data: DataView };
            const sensors = readSensors(reportId, data);
            if (!sensors) return;
            latest = sensors;
            frame ||= requestAnimationFrame(() => {
                frame = 0;
                setInput(latest);
            });
        };
        device.addEventListener('inputreport', read);
        device.receiveFeatureReport(CALIBRATION_REPORT_ID).catch(() => {});
        return () => {
            device.removeEventListener('inputreport', read);
            cancelAnimationFrame(frame);
        };
    }, [device]);

    return input;
}

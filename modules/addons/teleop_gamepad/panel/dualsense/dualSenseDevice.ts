/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useSyncExternalStore } from 'react';

const SONY_VENDOR_ID = 0x054c;
const DUALSENSE_PRODUCT_IDS = [0x0ce6, 0x0df2];
export const isDualSenseId = (id: string) => /dualsense|054c.*(0ce6|0df2)/i.test(id);

export interface HidDevice extends EventTarget {
    opened: boolean;
    productId: number;
    vendorId: number;
    collections: { outputReports?: { reportId?: number }[] }[];
    open(): Promise<void>;
    sendReport(reportId: number, data: Uint8Array): Promise<void>;
    receiveFeatureReport(reportId: number): Promise<DataView>;
}

type DualSense = typeof import('./parts.ts') & { hid: HidDevice };

interface Hid extends EventTarget {
    getDevices(): Promise<HidDevice[]>;
    requestDevice(options: { filters: { vendorId: number; productId: number }[] }): Promise<HidDevice[]>;
}

const hid = (): Hid | undefined => (navigator as unknown as { hid?: Hid }).hid;
const isDualSense = (device: HidDevice) =>
    device.vendorId === SONY_VENDOR_ID && DUALSENSE_PRODUCT_IDS.includes(device.productId);

let current: DualSense | null = null;
let opening: Promise<boolean> | null = null;
const listeners = new Set<() => void>();

function setCurrent(device: DualSense | null) {
    current = device;
    listeners.forEach((listener) => listener());
}

export function dropDualSense(device: HidDevice) {
    if (current?.hid === device) setCurrent(null);
}

function subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}

async function openFirst(devices: Promise<HidDevice[]>) {
    const found = (await devices).find(isDualSense) ?? null;
    if (found && !found.opened) await found.open();
    setCurrent(found && { ...await import('./parts.ts'), hid: found });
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
        const follow = () => { openGranted(); };
        follow();
        const api = hid();
        api?.addEventListener('connect', follow);
        api?.addEventListener('disconnect', follow);
        return () => {
            api?.removeEventListener('connect', follow);
            api?.removeEventListener('disconnect', follow);
        };
    }, []);
    return { supported: !!hid(), device, connect };
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { BLUETOOTH_REPORT_ID } from './dualsenseReport.ts';

type Vector = readonly [number, number, number];

export interface DualSenseInput {
    fingers: { x: number; y: number }[];
    padPressed: boolean;
    acceleration: Vector;
    rotation: Vector;
}

export const TOUCHPAD = { width: 1920, height: 1080 };

const USB_INPUT_REPORT_ID = 0x01;
const FULL_REPORT_LENGTH = 63;
const BUTTONS = 9;
const TOUCHPAD_CLICK = 0x02;
const GYROSCOPE = 15;
const ACCELEROMETER = 21;
const FINGERS = [32, 36];
const FINGER_LIFTED = 0x80;
const COUNTS_PER_DEGREE_PER_SECOND = 16;
const COUNTS_PER_G = 8192;

export function readSensors(reportId: number, data: DataView): DualSenseInput | null {
    const start = reportId === BLUETOOTH_REPORT_ID ? 1 : 0;
    if ((start === 0 && reportId !== USB_INPUT_REPORT_ID) || data.byteLength < start + FULL_REPORT_LENGTH) return null;
    const byte = (offset: number) => data.getUint8(start + offset);
    const vector = (offset: number, unit: number): Vector =>
        [0, 2, 4].map((step) => data.getInt16(start + offset + step, true) / unit) as unknown as Vector;
    return {
        fingers: FINGERS.filter((at) => !(byte(at) & FINGER_LIFTED)).map((at) => ({
            x: byte(at + 1) | ((byte(at + 2) & 0x0f) << 8),
            y: (byte(at + 2) >> 4) | (byte(at + 3) << 4),
        })),
        padPressed: !!(byte(BUTTONS) & TOUCHPAD_CLICK),
        acceleration: vector(ACCELEROMETER, COUNTS_PER_G),
        rotation: vector(GYROSCOPE, COUNTS_PER_DEGREE_PER_SECOND),
    };
}

export function tilt([right, up, towards]: Vector) {
    const degrees = (radians: number) => Math.round((radians * 180) / Math.PI);
    return { pitch: degrees(Math.atan2(0 - towards, Math.hypot(right, up))), roll: degrees(Math.atan2(0 - right, up)) };
}

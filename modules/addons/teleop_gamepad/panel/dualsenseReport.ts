/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const SONY_VENDOR_ID = 0x054c;
export const DUALSENSE_PRODUCT_IDS = [0x0ce6, 0x0df2];
export const USB_REPORT_ID = 0x02;
export const BLUETOOTH_REPORT_ID = 0x31;

export type Rgb = readonly [number, number, number];

// Byte offsets of the output report shared by USB and Bluetooth, as in Linux hid-playstation.
const COMMON_LENGTH = 47;
const VALID_FLAG0 = 0;
const RIGHT_TRIGGER_ENABLE = 0x04;
const RIGHT_TRIGGER = 10;
const STIFF = [0x01, 0, 255]; // the same resistance over the whole travel
const VALID_FLAG1 = 1;
const LIGHTBAR_CONTROL_ENABLE = 0x04;
const VALID_FLAG2 = 38;
const LIGHTBAR_SETUP_CONTROL_ENABLE = 0x02;
const LIGHTBAR_SETUP = 41;
const LIGHTBAR_OUT = 0x02;
const LIGHTBAR_RED = 44;
const BLUETOOTH_LENGTH = 77;
const BLUETOOTH_TAG = 0x10;
const BLUETOOTH_CRC_SEED = 0xa2;

function effects([red, green, blue]: Rgb, stiffR2: boolean): Uint8Array {
    const common = new Uint8Array(COMMON_LENGTH);
    common[VALID_FLAG0] = RIGHT_TRIGGER_ENABLE;
    if (stiffR2) common.set(STIFF, RIGHT_TRIGGER);
    common[VALID_FLAG1] = LIGHTBAR_CONTROL_ENABLE;
    // Ends the power-on light animation, which otherwise keeps the bar blue.
    common[VALID_FLAG2] = LIGHTBAR_SETUP_CONTROL_ENABLE;
    common[LIGHTBAR_SETUP] = LIGHTBAR_OUT;
    common.set([red, green, blue], LIGHTBAR_RED);
    return common;
}

export function crc32(bytes: Uint8Array): number {
    let crc = 0xffffffff;
    for (const byte of bytes) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
    return (crc ^ 0xffffffff) >>> 0;
}

/** The report body (without its id) that sets the light bar colour and R2's resistance. */
export function effectsReport(
    colour: Rgb, stiffR2: boolean, bluetooth: boolean, sequence = 0,
): { reportId: number; data: Uint8Array } {
    if (!bluetooth) return { reportId: USB_REPORT_ID, data: effects(colour, stiffR2) };
    const data = new Uint8Array(BLUETOOTH_LENGTH);
    data[0] = (sequence & 0x0f) << 4;
    data[1] = BLUETOOTH_TAG;
    data.set(effects(colour, stiffR2), 2);
    const signed = new Uint8Array([BLUETOOTH_CRC_SEED, BLUETOOTH_REPORT_ID, ...data.subarray(0, BLUETOOTH_LENGTH - 4)]);
    new DataView(data.buffer).setUint32(BLUETOOTH_LENGTH - 4, crc32(signed), true);
    return { reportId: BLUETOOTH_REPORT_ID, data };
}

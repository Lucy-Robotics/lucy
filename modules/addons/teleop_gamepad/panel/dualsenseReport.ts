/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const SONY_VENDOR_ID = 0x054c;
export const DUALSENSE_PRODUCT_IDS = [0x0ce6, 0x0df2];
export const isDualSenseId = (id: string) => /dualsense|054c.*(0ce6|0df2)/i.test(id);
export const USB_REPORT_ID = 0x02;
export const BLUETOOTH_REPORT_ID = 0x31;

export type Rgb = readonly [number, number, number];
export type TriggerEffect = keyof typeof TRIGGER_EFFECTS;

export interface Effects {
    colour?: Rgb;
    r2?: TriggerEffect | number[];
    l2?: TriggerEffect | number[];
    playerLights?: number;
}

// Byte offsets of the output report shared by USB and Bluetooth, as in Linux hid-playstation.
const COMMON_LENGTH = 47;
const VALID_FLAG0 = 0;
const RIGHT_TRIGGER_ENABLE = 0x04;
const LEFT_TRIGGER_ENABLE = 0x08;
const RIGHT_TRIGGER = 10;
const LEFT_TRIGGER = 21;
const TRIGGER_EFFECTS = {
    free: [],
    stiff: [0x01, 0, 255], // the same resistance over the whole travel
};
const VALID_FLAG1 = 1;
const LIGHTBAR_CONTROL_ENABLE = 0x04;
const PLAYER_LIGHTS_ENABLE = 0x10;
const VALID_FLAG2 = 38;
const LIGHTBAR_SETUP_CONTROL_ENABLE = 0x02;
const LIGHTBAR_SETUP = 41;
const LIGHTBAR_OUT = 0x02;
const PLAYER_LIGHTS = 43;
const LIGHTBAR_RED = 44;
const BLUETOOTH_LENGTH = 77;
const BLUETOOTH_TAG = 0x10;
const BLUETOOTH_CRC_SEED = 0xa2;

const triggerBytes = (effect: TriggerEffect | number[]) => (typeof effect === 'string' ? TRIGGER_EFFECTS[effect] : effect);

function common({ colour, r2, l2, playerLights }: Effects): Uint8Array {
    const report = new Uint8Array(COMMON_LENGTH);
    if (r2) {
        report[VALID_FLAG0] = RIGHT_TRIGGER_ENABLE;
        report.set(triggerBytes(r2), RIGHT_TRIGGER);
    }
    if (l2) {
        report[VALID_FLAG0] |= LEFT_TRIGGER_ENABLE;
        report.set(triggerBytes(l2), LEFT_TRIGGER);
    }
    if (playerLights !== undefined) {
        report[VALID_FLAG1] = PLAYER_LIGHTS_ENABLE;
        report[PLAYER_LIGHTS] = playerLights;
    }
    if (!colour) return report;
    report[VALID_FLAG1] |= LIGHTBAR_CONTROL_ENABLE;
    // Ends the power-on light animation, which otherwise keeps the bar blue.
    report[VALID_FLAG2] = LIGHTBAR_SETUP_CONTROL_ENABLE;
    report[LIGHTBAR_SETUP] = LIGHTBAR_OUT;
    report.set(colour, LIGHTBAR_RED);
    return report;
}

export function crc32(bytes: Uint8Array): number {
    let crc = 0xffffffff;
    for (const byte of bytes) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
    return (crc ^ 0xffffffff) >>> 0;
}

/** The report body, without its id, that sets the lights and the triggers. */
export function effectsReport(effects: Effects, bluetooth: boolean, sequence = 0): { reportId: number; data: Uint8Array } {
    if (!bluetooth) return { reportId: USB_REPORT_ID, data: common(effects) };
    const data = new Uint8Array(BLUETOOTH_LENGTH);
    data[0] = (sequence & 0x0f) << 4;
    data[1] = BLUETOOTH_TAG;
    data.set(common(effects), 2);
    const signed = new Uint8Array([BLUETOOTH_CRC_SEED, BLUETOOTH_REPORT_ID, ...data.subarray(0, BLUETOOTH_LENGTH - 4)]);
    new DataView(data.buffer).setUint32(BLUETOOTH_LENGTH - 4, crc32(signed), true);
    return { reportId: BLUETOOTH_REPORT_ID, data };
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const HEADER_BYTES = 16;

export type JointFrame = { seq: number; tUs: number; durationMs: number; joints: number[] };

export function encodeJointFrame(frame: JointFrame): ArrayBuffer {
    const buffer = new ArrayBuffer(HEADER_BYTES + 4 * frame.joints.length);
    const view = new DataView(buffer);
    view.setUint32(0, frame.seq >>> 0, true);
    view.setBigUint64(4, BigInt(Math.max(0, Math.floor(frame.tUs))), true);
    view.setUint16(12, Math.min(0xffff, Math.max(0, Math.round(frame.durationMs))), true);
    view.setUint16(14, frame.joints.length, true);
    frame.joints.forEach((joint, i) => view.setFloat32(HEADER_BYTES + 4 * i, joint, true));
    return buffer;
}

export function decodeJointFrame(buffer: ArrayBuffer): JointFrame | null {
    if (buffer.byteLength < HEADER_BYTES) return null;
    const view = new DataView(buffer);
    const count = view.getUint16(14, true);
    if (buffer.byteLength !== HEADER_BYTES + 4 * count) return null;
    return {
        seq: view.getUint32(0, true),
        tUs: Number(view.getBigUint64(4, true)),
        durationMs: view.getUint16(12, true),
        joints: Array.from({ length: count }, (_, i) => view.getFloat32(HEADER_BYTES + 4 * i, true)),
    };
}

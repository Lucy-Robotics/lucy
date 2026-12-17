/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export type Point3D = { x: number; y: number; z: number };

export function clamp(value: number, min: number, max: number): number {
    return Math.min(Math.max(value, min), max);
}

export function distance3D(a: Point3D, b: Point3D): number {
    return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
}

export function bendAngle(a: Point3D, b: Point3D, c: Point3D): number {
    const ba = { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
    const bc = { x: c.x - b.x, y: c.y - b.y, z: c.z - b.z };
    const lengths = Math.hypot(ba.x, ba.y, ba.z) * Math.hypot(bc.x, bc.y, bc.z);
    if (lengths === 0) return 0;
    const cos = clamp((ba.x * bc.x + ba.y * bc.y + ba.z * bc.z) / lengths, -1, 1);
    return Math.PI - Math.acos(cos);
}

export function toPixelSpace(landmarks: Point3D[], width: number, height: number): Point3D[] {
    return landmarks.map((p) => ({ x: p.x * width, y: p.y * height, z: p.z * width }));
}

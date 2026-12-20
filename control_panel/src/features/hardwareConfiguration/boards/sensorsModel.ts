/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const DYNAMIC_JOINT_STATES_TOPIC = '/dynamic_joint_states';
export const DYNAMIC_JOINT_STATES_TYPE = 'control_msgs/msg/DynamicJointState';
export const SENSOR_SUFFIX = '_sensors';
export const SENSOR_INPUTS = 6;

export interface DynamicJointStateMessage {
    joint_names?: string[];
    interface_values?: { interface_names?: string[]; values?: unknown[] }[];
}

export interface BoardSensors {
    boardId: string;
    inputs: (number | null)[];
    voltage: number | null;
    current: number | null;
    temperature: number | null;
}

const finite = (value: unknown): number | null =>
    typeof value === 'number' && Number.isFinite(value) ? value : null;

export function parseBoardSensors(message: DynamicJointStateMessage | null): Record<string, BoardSensors> {
    const names = message?.joint_names ?? [];
    const states = message?.interface_values ?? [];
    const boards: Record<string, BoardSensors> = {};
    names.forEach((name, index) => {
        if (!name.endsWith(SENSOR_SUFFIX)) return;
        const interfaceNames = states[index]?.interface_names ?? [];
        const values = states[index]?.values ?? [];
        const read = (interfaceName: string) => finite(values[interfaceNames.indexOf(interfaceName)]);
        const boardId = name.slice(0, -SENSOR_SUFFIX.length);
        boards[boardId] = {
            boardId,
            inputs: Array.from({ length: SENSOR_INPUTS }, (_, input) => read(`input_${input}`)),
            voltage: read('voltage'),
            current: read('current'),
            temperature: read('temperature'),
        };
    });
    return boards;
}

export function sameSensors(a: Record<string, BoardSensors>, b: Record<string, BoardSensors>): boolean {
    return JSON.stringify(a) === JSON.stringify(b);
}

export function isLive(sensors: BoardSensors | undefined): boolean {
    if (!sensors) return false;
    return [...sensors.inputs, sensors.voltage, sensors.current, sensors.temperature].some(
        (value) => value !== null,
    );
}

export function formatReading(value: number | null, unit: string, digits = 2): string {
    return value === null ? 'no data' : `${value.toFixed(digits)} ${unit}`;
}

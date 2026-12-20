/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const INTERNAL_BUS = 'internal';
export const PCA_BUS = 'pca0';
export const PCA_KIND = 'i2c_pca9685';
export const PCA_DEFAULT_ADDRESS = 0x40;
export const PCA_DEFAULT_FREQUENCY_HZ = 50;
export const PCA_CHANNELS = 16;
export const SHARED_SLICE_PADS: readonly number[] = [17, 18];

interface BusDoc {
    id: string;
    kind: string;
    channels?: number;
    address?: number;
    frequency_hz?: number;
}

interface BoardDoc {
    serial_id?: string;
    buses?: BusDoc[];
    firmware_target?: string;
    [key: string]: unknown;
}

interface ActuatorDoc {
    id: string;
    board: string;
    urdf_joint?: string;
    servo_type?: string;
    bus?: string;
    channel?: number;
    physical_pin?: number;
    enabled?: boolean;
    [key: string]: unknown;
}

export interface HardwareDoc {
    boards?: Record<string, BoardDoc>;
    actuators?: ActuatorDoc[];
    firmware?: { source_dir?: string; build_dir?: string };
    [key: string]: unknown;
}

export interface BusInfo {
    id: string;
    kind: string;
    channels: number;
    address?: number;
}

export interface BoardInfo {
    id: string;
    serialId: string;
    buses: BusInfo[];
}

export interface BoardRow {
    id: string;
    urdfJoint: string;
    bus: string;
    slot: number;
    enabled: boolean;
    servoType: string;
}

const boardsOf = (doc: HardwareDoc): Record<string, BoardDoc> => doc.boards ?? {};
const actuatorsOf = (doc: HardwareDoc): ActuatorDoc[] => (Array.isArray(doc.actuators) ? doc.actuators : []);
const clone = (doc: HardwareDoc): HardwareDoc => structuredClone(doc);
export const actuatorNamed =(doc: HardwareDoc, rowId: string): ActuatorDoc => {
    const row = actuatorsOf(doc).find((candidate) => candidate.id === rowId);
    if (!row) throw new Error(`Unknown actuator ${rowId}`);
    return row;
};
const busesOf = (doc: HardwareDoc, boardId: string): BusDoc[] => {
    const buses = boardsOf(doc)[boardId]?.buses;
    if (!buses) throw new Error(`Board ${boardId} declares no buses`);
    return buses;
};

export function listBoards(doc: HardwareDoc): BoardInfo[] {
    return Object.entries(boardsOf(doc))
        .filter(([, board]) => Array.isArray(board?.buses))
        .map(([id, board]) => ({
            id,
            serialId: String(board.serial_id ?? ''),
            buses: (board.buses ?? []).map((bus) => ({
                id: String(bus.id),
                kind: String(bus.kind),
                channels: Number(bus.channels ?? PCA_CHANNELS),
                address: bus.address === undefined ? undefined : Number(bus.address),
            })),
        }));
}

export function boardRows(doc: HardwareDoc, boardId: string): BoardRow[] {
    return actuatorsOf(doc)
        .filter((row) => row.board === boardId)
        .map((row) => {
            const bus = String(row.bus ?? INTERNAL_BUS);
            return {
                id: String(row.id),
                urdfJoint: String(row.urdf_joint ?? ''),
                bus,
                slot: Number(bus === INTERNAL_BUS ? row.physical_pin : row.channel),
                enabled: Boolean(row.enabled),
                servoType: String(row.servo_type ?? ''),
            };
        });
}

export function hasPca(board: BoardInfo): boolean {
    return board.buses.some((bus) => bus.kind === PCA_KIND);
}

export function withSerial(doc: HardwareDoc, boardId: string, serialId: string): HardwareDoc {
    const next = clone(doc);
    boardsOf(next)[boardId].serial_id = serialId.trim();
    return next;
}

export function withPca(doc: HardwareDoc, boardId: string, address: number): HardwareDoc {
    const next = clone(doc);
    const buses = busesOf(next, boardId);
    const existing = buses.find((bus) => bus.kind === PCA_KIND);
    if (existing) {
        existing.address = address;
        return next;
    }
    buses.push({ id: PCA_BUS, kind: PCA_KIND, address, frequency_hz: PCA_DEFAULT_FREQUENCY_HZ });
    return next;
}

export function pcaRemovalBlockers(doc: HardwareDoc, boardId: string): string[] {
    return boardRows(doc, boardId)
        .filter((row) => row.bus !== INTERNAL_BUS)
        .map((row) => `${row.id} is mapped to ${row.bus} channel ${row.slot}`);
}

export function withoutPca(doc: HardwareDoc, boardId: string): HardwareDoc {
    const blockers = pcaRemovalBlockers(doc, boardId);
    if (blockers.length > 0) throw new Error(`Cannot remove the PCA9685: ${blockers.join('; ')}`);
    const next = clone(doc);
    boardsOf(next)[boardId].buses = busesOf(next, boardId).filter((bus) => bus.kind !== PCA_KIND);
    return next;
}

export function withRowEnabled(doc: HardwareDoc, rowId: string, enabled: boolean): HardwareDoc {
    const next = clone(doc);
    actuatorNamed(next, rowId).enabled = enabled;
    return next;
}

export const SERVO_TYPES = ['180', '270', '300'];
const TRAVEL_BOUND_KEYS = ['limit_min', 'limit_max', 'default'];

export function withRowServoType(doc: HardwareDoc, rowId: string, servoType: string): HardwareDoc {
    if (!SERVO_TYPES.includes(servoType)) throw new Error(`Unknown servo type ${servoType}`);
    const next = clone(doc);
    const row = actuatorNamed(next, rowId);
    row.servo_type = servoType;
    const travel = (Number(servoType) * Math.PI) / 180;
    for (const key of TRAVEL_BOUND_KEYS) {
        const value = row[key];
        if (typeof value === 'number') row[key] = Math.min(Math.max(value, 0), travel);
    }
    return next;
}

export function withRowSlot(doc: HardwareDoc, rowId: string, bus: string, slot: number): HardwareDoc {
    const next = clone(doc);
    const row = actuatorNamed(next, rowId);
    if (bus === INTERNAL_BUS) {
        delete row.bus;
        delete row.channel;
        row.physical_pin = slot;
    } else {
        delete row.physical_pin;
        row.bus = bus;
        row.channel = slot;
    }
    return next;
}

export function uf2Path(doc: HardwareDoc, boardId: string): string {
    const firmware = doc.firmware ?? {};
    const target = boardsOf(doc)[boardId]?.firmware_target ?? '';
    return `modules/${firmware.source_dir ?? ''}/${firmware.build_dir ?? 'build'}/${target}.uf2`;
}

export function slotCount(board: BoardInfo, bus: string): number {
    return board.buses.find((candidate) => candidate.id === bus)?.channels ?? 0;
}

export function slotConflicts(doc: HardwareDoc, boardId: string): string[] {
    const claimed = new Map<string, string>();
    const problems: string[] = [];
    for (const row of boardRows(doc, boardId).filter((candidate) => candidate.enabled)) {
        const key = `${row.bus}:${row.slot}`;
        const other = claimed.get(key);
        if (other) problems.push(`${row.id} and ${other} both use ${row.bus} ${row.slot}`);
        else claimed.set(key, row.id);
    }
    return problems;
}

export function sharedSliceWarnings(doc: HardwareDoc, boardId: string): string[] {
    const used = boardRows(doc, boardId).filter(
        (row) => row.enabled && row.bus === INTERNAL_BUS && SHARED_SLICE_PADS.includes(row.slot),
    );
    if (used.length === 0) return [];
    return [
        `Pads ${SHARED_SLICE_PADS.join(' and ')} share one PWM slice and cannot be driven independently: ` +
            `${used.map((row) => `${row.id} (pad ${row.slot})`).join(', ')}`,
    ];
}

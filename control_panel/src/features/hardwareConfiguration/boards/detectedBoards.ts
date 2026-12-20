/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { withSerial, type HardwareDoc } from './boardsModel.ts';

export const KIND_RP2040_RUNNING = 'rp2040_running';
export const KIND_RP2040_BOOTSEL = 'rp2040_bootsel';

export interface DetectedBoard {
    kind: string;
    serial: string;
    label: string;
    location: string;
}

export interface ListBoardsReply {
    kinds?: string[];
    serials?: string[];
    labels?: string[];
    locations?: string[];
}

export function parseDetectedBoards(reply: ListBoardsReply): DetectedBoard[] {
    return (reply.kinds ?? []).map((kind, index) => ({
        kind,
        serial: reply.serials?.[index] ?? '',
        label: reply.labels?.[index] ?? kind,
        location: reply.locations?.[index] ?? '',
    }));
}

export function sameDetected(a: DetectedBoard[], b: DetectedBoard[]): boolean {
    return JSON.stringify(a) === JSON.stringify(b);
}

export function supportedBoards(detected: DetectedBoard[]): DetectedBoard[] {
    return detected.filter((board) => board.kind === KIND_RP2040_RUNNING || board.kind === KIND_RP2040_BOOTSEL);
}

export function choiceKey(board: DetectedBoard): string {
    return `${board.kind}:${board.serial || board.location}`;
}

const SUFFIX_BYTES = 4;

export function randomSuffix(): string {
    const bytes = new Uint8Array(SUFFIX_BYTES);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
}

const serialStem = (boardId: string) => `lucy${boardId.replace(/[^0-9A-Za-z]/g, '')}`;

export function generatedSerial(boardId: string, suffix: string = randomSuffix()): string {
    return `${serialStem(boardId)}${suffix}`;
}

export function isGeneratedSerial(serial: string, boardId: string): boolean {
    return new RegExp(`^${serialStem(boardId)}[0-9a-f]{${SUFFIX_BYTES * 2}}$`).test(serial);
}

export function serialFor(detected: DetectedBoard, boardId: string): string {
    return detected.kind === KIND_RP2040_BOOTSEL ? generatedSerial(boardId) : detected.serial;
}

export function selectedChoice(choices: DetectedBoard[], boardId: string, serial: string): DetectedBoard | undefined {
    const running = choices.find((choice) => choice.kind === KIND_RP2040_RUNNING && choice.serial === serial);
    if (running) return running;
    if (!isGeneratedSerial(serial, boardId)) return undefined;
    return choices.find((choice) => choice.kind === KIND_RP2040_BOOTSEL);
}

export function withAutoSerial(doc: HardwareDoc, boardId: string): HardwareDoc {
    const current = doc.boards?.[boardId]?.serial_id ?? '';
    return current === '' ? withSerial(doc, boardId, generatedSerial(boardId)) : doc;
}

export function connectedState(detected: DetectedBoard[], serial: string): 'connected' | 'absent' | 'new-board' {
    if (serial !== '' && detected.some((board) => board.kind === KIND_RP2040_RUNNING && board.serial === serial)) {
        return 'connected';
    }
    return detected.some((board) => board.kind === KIND_RP2040_BOOTSEL) ? 'new-board' : 'absent';
}

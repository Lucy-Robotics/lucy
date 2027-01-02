/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MeshPayload } from '../ros/handlers/Mesh.handler.ts';
import { RobotStream } from './robotStream.ts';

const STREAMS = 4;
const HEADER_BYTES = 5;
const ENCODING_OF_TAG: Record<number, string> = { 1: 'glb', 2: 'zlib', 3: 'utf8' };

async function* readFrames(body: ReadableStream<Uint8Array>): AsyncGenerator<{ tag: number; bytes: Uint8Array }> {
    const reader = body.getReader();
    let chunk: Uint8Array = new Uint8Array(0);
    const take = async (size: number) => {
        const bytes = new Uint8Array(size);
        let filled = 0;
        while (filled < size) {
            if (chunk.length === 0) {
                const { done, value } = await reader.read();
                if (done) return null;
                chunk = value;
                continue;
            }
            const part = chunk.subarray(0, size - filled);
            bytes.set(part, filled);
            filled += part.length;
            chunk = chunk.subarray(part.length);
        }
        return bytes;
    };
    for (;;) {
        const header = await take(HEADER_BYTES);
        const bytes = header && await take(new DataView(header.buffer).getUint32(1, true));
        if (!bytes) return;
        yield { tag: header[0], bytes };
    }
}

function toPayload(tag: number, bytes: Uint8Array): MeshPayload | null {
    const encoding = ENCODING_OF_TAG[tag];
    if (!encoding) return null;
    if (encoding === 'utf8') return { data: new TextDecoder().decode(bytes), encoding };
    return { data: '', encoding, bytes };
}

export function streamApiMeshes(paths: string[], quality: string, signal: AbortSignal): Map<string, Promise<MeshPayload | null>> {
    const meshes = new Map<string, Promise<MeshPayload | null>>();
    const stream = RobotStream.getInstance();
    if (!stream.isOpen) return meshes;
    const settle = new Map<string, (payload: MeshPayload | null) => void>();
    for (const path of new Set(paths)) meshes.set(path, new Promise((resolve) => settle.set(path, resolve)));

    const load = async (share: string[]) => {
        let next = 0;
        try {
            const response = await fetch(`${stream.basePath}/robot/meshes`, {
                method: 'POST',
                headers: { 'content-type': 'application/json' },
                body: JSON.stringify({ paths: share, quality }),
                signal,
            });
            if (!response.ok || !response.body) return;
            for await (const { tag, bytes } of readFrames(response.body)) settle.get(share[next++])?.(toPayload(tag, bytes));
        } catch (e) {
            if (!signal.aborted) console.warn('[meshStreams] stream lost, asking for its meshes one by one', e);
        } finally {
            for (const path of share.slice(next)) settle.get(path)?.(null);
        }
    };
    const unique = [...meshes.keys()];
    for (let i = 0; i < Math.min(STREAMS, unique.length); i++) void load(unique.filter((_, j) => j % STREAMS === i));
    return meshes;
}

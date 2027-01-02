/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MeshQuality } from '../../Constants/meshQuality.ts';
import { streamApiMeshes } from '../api/meshStreams.ts';
import { MeshHandler, type MeshPayload } from '../ros/handlers/Mesh.handler.ts';

export type MeshSource = (path: string) => Promise<MeshPayload>;

export function openMeshSource(paths: string[], quality: MeshQuality, signal: AbortSignal): MeshSource {
    const streamed = streamApiMeshes(paths, quality, signal);
    const asked = new Map<string, Promise<MeshPayload>>();
    return (path) => {
        let mesh = asked.get(path);
        if (!mesh) {
            mesh = Promise.resolve(streamed.get(path)).then((payload) => {
                if (payload) return payload;
                signal.throwIfAborted();
                return MeshHandler.getMesh(path, quality);
            });
            asked.set(path, mesh);
        }
        return mesh;
    };
}

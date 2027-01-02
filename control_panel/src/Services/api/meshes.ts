/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MeshPayload } from '../ros/handlers/Mesh.handler.ts';
import { RobotStream } from './robotStream.ts';

const ENCODING_HEADER = 'x-lucy-mesh-encoding';

export async function fetchApiMesh(path: string, quality = ''): Promise<MeshPayload | null> {
    const stream = RobotStream.getInstance();
    if (!stream.isOpen) return null;
    let response: Response;
    try {
        response = await fetch(`${stream.basePath}/robot/mesh?${new URLSearchParams({ path, quality })}`);
    } catch {
        return null;
    }
    if (response.status === 404) throw new Error(`${await response.text()} (${path})`);
    if (!response.ok) return null;
    const encoding = response.headers.get(ENCODING_HEADER) ?? '';
    if (encoding === 'utf8') return { data: await response.text(), encoding };
    return { data: '', encoding, bytes: new Uint8Array(await response.arrayBuffer()) };
}

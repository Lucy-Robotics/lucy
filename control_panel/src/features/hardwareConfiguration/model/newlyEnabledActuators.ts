/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { asMapping } from './documentHelpers.ts';

type Actuator = Record<string, unknown>;
type HardwareDoc = Record<string, unknown> | null | undefined;

function actuatorsFromDoc(doc: HardwareDoc): Map<string, Actuator> {
    const out = new Map<string, Actuator>();
    if (!doc || !Array.isArray(doc.actuators)) return out;
    for (const a of doc.actuators) {
        const m = asMapping(a);
        const id = String(m?.id ?? '').trim();
        if (m && id) out.set(id, m);
    }
    return out;
}

function actuatorLabel(a: Actuator, id: string): string {
    const urdf = String(a.urdf_joint ?? '').trim();
    return urdf ? `${id} (${urdf})` : id;
}

/**
 * Actuators the target preset enables and the active one does not (a missing
 * `enabled` counts as disabled). The next firmware flash makes them drive real
 * servos, so the caller asks for a confirmation first.
 */
export function newlyEnabledActuators(
    activeDoc: HardwareDoc,
    targetDoc: HardwareDoc,
): { actuatorId: string; label: string }[] {
    const active = actuatorsFromDoc(activeDoc);
    return [...actuatorsFromDoc(targetDoc)]
        .filter(([id, a]) => a.enabled === true && active.get(id)?.enabled !== true)
        .map(([id, a]) => ({ actuatorId: id, label: actuatorLabel(a, id) }));
}

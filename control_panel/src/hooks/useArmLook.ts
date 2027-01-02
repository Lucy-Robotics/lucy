/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { URDFRobot } from 'urdf-loader';
import type { ArmLook, ArmLookRole } from '../features/panelModules.ts';

const looks = new WeakMap<URDFRobot, Map<ArmLookRole, Promise<ArmLook | null>>>();

function lookOf(robot: URDFRobot, role: ArmLookRole): Promise<ArmLook | null> {
    const byRole = looks.get(robot) ?? new Map<ArmLookRole, Promise<ArmLook | null>>();
    looks.set(robot, byRole);
    let look = byRole.get(role);
    if (!look) {
        look = import('../features/panelModules.ts')
            .then(({ armLookBuilder }) => armLookBuilder(role)?.(robot) ?? null)
            .catch(() => null);
        byRole.set(role, look);
    }
    return look;
}

/** The robot dressed for `role` once its parts are ready; null meanwhile, or when no module dresses it. */
export function useArmLook(robot: URDFRobot | null, role: ArmLookRole | null): ArmLook | null {
    const [look, setLook] = useState<{ robot: URDFRobot; role: ArmLookRole; look: ArmLook | null } | null>(null);
    useEffect(() => {
        if (!robot || !role) return undefined;
        let alive = true;
        void lookOf(robot, role).then((built) => { if (alive) setLook({ robot, role, look: built }); });
        return () => { alive = false; };
    }, [robot, role]);
    return look && look.robot === robot && look.role === role ? look.look : null;
}

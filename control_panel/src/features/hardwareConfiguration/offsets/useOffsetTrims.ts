/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useActiveHardwareRos } from '../../../contexts/ActiveHardwareRosContext.tsx';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { useRobotDescription } from '../../../hooks/useUrdfJointLimits.ts';
import { applyActivePreset } from '../applyActivePreset.ts';
import { saveOffsetTrims, type SavedTrims } from './saveOffsetTrims.ts';
import {
    clampCorrection,
    pendingCorrections,
    trimmableActuators,
    type Corrections,
} from './offsetTrimModel.ts';

export type TrimPhase = 'editing' | 'applying' | 'applied' | 'failed';

export function useOffsetTrims() {
    const { activeHardwareDoc, serverRobotPackage, refetchActiveHardware } = useActiveHardwareRos();
    const { runningOffsets } = useRobotDescription(useRosConnection().isConnected);
    const [corrections, setCorrections] = useState<Corrections>({});
    const [phase, setPhase] = useState<TrimPhase>('editing');
    const [detail, setDetail] = useState('');
    const [applied, setApplied] = useState<SavedTrims | null>(null);
    /** A zero for each joint saved but not loaded: resetting it must still rewrite the preset. */
    const [notLoaded, setNotLoaded] = useState<Corrections>({});
    const mounted = useRef(true);

    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
        };
    }, []);

    const clearCorrections = useCallback(() => {
        setCorrections({});
        setNotLoaded({});
    }, []);

    // The corrections are relative to the offsets the controllers run with.
    useEffect(clearCorrections, [runningOffsets, clearCorrections]);

    const actuators = useMemo(() => trimmableActuators(activeHardwareDoc), [activeHardwareDoc]);
    const pending = useMemo(
        () => ({ ...notLoaded, ...pendingCorrections(corrections) }),
        [notLoaded, corrections],
    );
    const pendingCount = Object.keys(pending).length;

    const setCorrection = useCallback((joint: string, rad: number) => {
        setCorrections((prev) => ({ ...prev, [joint]: clampCorrection(rad) }));
        setPhase((p) => (p === 'applying' ? p : 'editing'));
    }, []);

    const resetAll = useCallback(() => {
        setCorrections({});
        setPhase('editing');
    }, []);

    const apply = useCallback(async () => {
        if (pendingCount === 0) return;
        const onProgress = (text: string) => mounted.current && setDetail(text);
        setPhase('applying');
        try {
            const saved = await saveOffsetTrims({ corrections: pending, runningOffsets, onProgress });
            setNotLoaded(Object.fromEntries(Object.keys(pending).map((joint) => [joint, 0])));
            onProgress('Regenerating and reloading the controllers…');
            await applyActivePreset(serverRobotPackage, onProgress).finally(refetchActiveHardware);
            if (!mounted.current) return;
            setApplied(saved);
            clearCorrections();
            setPhase('applied');
            setDetail('');
        } catch (e) {
            if (!mounted.current) return;
            setPhase('failed');
            setDetail(e instanceof Error ? e.message : String(e));
        }
    }, [pending, pendingCount, runningOffsets, clearCorrections, serverRobotPackage, refetchActiveHardware]);

    return {
        actuators,
        corrections,
        pendingCount,
        setCorrection,
        resetAll,
        phase,
        busy: phase === 'applying',
        detail,
        applied,
        apply,
    };
}

export type OffsetTrims = ReturnType<typeof useOffsetTrims>;

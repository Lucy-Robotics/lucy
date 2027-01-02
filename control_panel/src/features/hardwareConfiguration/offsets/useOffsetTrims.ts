/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useActiveHardwareRos } from '../../../contexts/ActiveHardwareRosContext.tsx';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { useRobotDescription } from '../../../hooks/useUrdfJointLimits.ts';
import { sameReadings } from '../../../hooks/useThrottledJointReadings.ts';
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
    /** A zero for each joint saved since the last successful reload: APPLY must still save it and reload. */
    const [notLoaded, setNotLoaded] = useState<Corrections>({});
    const mounted = useRef(true);

    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
        };
    }, []);

    // The corrections are relative to the offsets the controllers run with, unknown while disconnected.
    const correctedOffsets = useRef(runningOffsets);
    useEffect(() => {
        if (runningOffsets.size === 0 || sameReadings(correctedOffsets.current, runningOffsets)) return;
        correctedOffsets.current = runningOffsets;
        setCorrections({});
    }, [runningOffsets]);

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
            await applyActivePreset(serverRobotPackage, saved.configName, onProgress).finally(refetchActiveHardware);
            if (!mounted.current) return;
            setApplied(saved);
            setCorrections({});
            setNotLoaded({});
            setPhase('applied');
            setDetail('');
        } catch (e) {
            if (!mounted.current) return;
            setPhase('failed');
            setDetail(e instanceof Error ? e.message : String(e));
        }
    }, [pending, pendingCount, runningOffsets, serverRobotPackage, refetchActiveHardware]);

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

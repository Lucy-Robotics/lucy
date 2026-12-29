/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useActiveHardwareRos } from '../../../contexts/ActiveHardwareRosContext.tsx';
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
    const [corrections, setCorrections] = useState<Corrections>({});
    const [phase, setPhase] = useState<TrimPhase>('editing');
    const [detail, setDetail] = useState('');
    const [applied, setApplied] = useState<SavedTrims | null>(null);
    /** Saved in the active preset, but the pipeline has not succeeded since. */
    const [unapplied, setUnapplied] = useState<SavedTrims | null>(null);
    const mounted = useRef(true);

    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
        };
    }, []);

    const actuators = useMemo(() => trimmableActuators(activeHardwareDoc), [activeHardwareDoc]);
    const pending = useMemo(() => pendingCorrections(corrections), [corrections]);
    const pendingCount = Object.keys(pending).length;
    const canApply = pendingCount > 0 || unapplied !== null;

    const setCorrection = useCallback((joint: string, rad: number) => {
        setCorrections((prev) => ({ ...prev, [joint]: clampCorrection(rad) }));
        setPhase((p) => (p === 'applying' ? p : 'editing'));
    }, []);

    const resetAll = useCallback(() => {
        setCorrections({});
        setPhase('editing');
    }, []);

    const apply = useCallback(async () => {
        if (!canApply) return;
        const onProgress = (text: string) => mounted.current && setDetail(text);
        setPhase('applying');
        try {
            let saved = unapplied;
            if (pendingCount > 0) {
                saved = await saveOffsetTrims({ corrections: pending, onProgress });
                setUnapplied(saved);
                setCorrections({});
            }
            onProgress('Regenerating and reloading the controllers…');
            await applyActivePreset(serverRobotPackage, onProgress).finally(refetchActiveHardware);
            if (!mounted.current) return;
            setApplied(saved);
            setUnapplied(null);
            setPhase('applied');
            setDetail('');
        } catch (e) {
            if (!mounted.current) return;
            setPhase('failed');
            setDetail(e instanceof Error ? e.message : String(e));
        }
    }, [canApply, pending, pendingCount, unapplied, serverRobotPackage, refetchActiveHardware]);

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
        unapplied,
        canApply,
        apply,
    };
}

export type OffsetTrims = ReturnType<typeof useOffsetTrims>;

/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ROUTES } from '../../../Constants/routes.ts';
import { useActiveHardwareRos } from '../../../contexts/ActiveHardwareRosContext.tsx';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import type { HardwareDoc } from './boardsModel.ts';
import { isSettling, needsFirstSetup, ONBOARDING_SEEN_KEY, SETTLE_TIMEOUT_MS } from './onboarding.ts';

export function useFirstSetupRouting(): boolean {
    const navigate = useNavigate();
    const { pathname } = useLocation();
    const { isConnected } = useRosConnection();
    const active = useActiveHardwareRos();
    const [timedOut, setTimedOut] = useState(false);

    const doc = active.activeHardwareDoc as HardwareDoc | null;
    const loaded = !active.activeHardwareLoading && active.activeHardwareFetchEpoch > 0;
    const route = needsFirstSetup({
        hardwareBackend: active.hardwareBackend,
        loaded,
        doc,
        activeName: active.activeHardwareConfigName,
        flashedName: active.serverFlashedConfigName,
        alreadyShown: sessionStorage.getItem(ONBOARDING_SEEN_KEY) === '1',
    });

    useEffect(() => {
        if (!isConnected) {
            setTimedOut(false);
            return;
        }
        const timer = window.setTimeout(() => setTimedOut(true), SETTLE_TIMEOUT_MS);
        return () => window.clearTimeout(timer);
    }, [isConnected]);

    useEffect(() => {
        if (!route || pathname !== ROUTES.control) return;
        sessionStorage.setItem(ONBOARDING_SEEN_KEY, '1');
        navigate(ROUTES.robotConfiguration, { replace: true });
    }, [route, pathname, navigate]);

    return isSettling({
        connected: isConnected,
        loaded,
        modeKnown: active.hardwareModeKnown,
        redirecting: route && pathname === ROUTES.control,
        timedOut,
    });
}

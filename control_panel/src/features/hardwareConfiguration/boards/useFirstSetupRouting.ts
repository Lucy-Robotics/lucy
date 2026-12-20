/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ROUTES } from '../../../Constants/routes.ts';
import { useActiveHardwareRos } from '../../../contexts/ActiveHardwareRosContext.tsx';
import type { HardwareDoc } from './boardsModel.ts';
import { needsFirstSetup, ONBOARDING_SEEN_KEY } from './onboarding.ts';

export function useFirstSetupRouting(): void {
    const navigate = useNavigate();
    const { pathname } = useLocation();
    const active = useActiveHardwareRos();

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
        if (!route || pathname !== ROUTES.control) return;
        sessionStorage.setItem(ONBOARDING_SEEN_KEY, '1');
        navigate(ROUTES.robotConfiguration);
    }, [route, pathname, navigate]);
}

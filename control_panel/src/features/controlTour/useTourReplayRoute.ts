/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ROUTES } from '../../Constants/routes.ts';
import { TOUR_REPLAY_EVENT } from './tourCompletion.ts';

export function useTourReplayRoute() {
    const navigate = useNavigate();
    useEffect(() => {
        const openControlPage = () => void navigate(ROUTES.control);
        window.addEventListener(TOUR_REPLAY_EVENT, openControlPage);
        return () => window.removeEventListener(TOUR_REPLAY_EVENT, openControlPage);
    }, [navigate]);
}

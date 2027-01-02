/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { isAnotherPage } from '../features/panelModules.ts';

/** The panel starts again when an addon is added, removed or changed: each new connection to lucyd compares its page with this one. */
export function useIsPageOutdated(): boolean {
    const { status } = useRobotInstancesContext();
    const [isOutdated, setIsOutdated] = useState(false);
    useEffect(() => {
        if (status !== 'connected') return;
        const request = new AbortController();
        fetch('/', { cache: 'no-store', signal: request.signal })
            .then(async (reply) => { if (reply.ok) setIsOutdated(isAnotherPage(await reply.text())); })
            .catch(() => undefined);
        return () => request.abort();
    }, [status]);
    return isOutdated;
}

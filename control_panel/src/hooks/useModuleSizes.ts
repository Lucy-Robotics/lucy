/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { ModuleSizes } from '../Utils/moduleSizes.ts';

export function useModuleSizes(installed: string[], isUpdating = false): ModuleSizes {
    const [sizes, setSizes] = useState<ModuleSizes>({});
    const change = installed.join();
    useEffect(() => {
        const request = new AbortController();
        fetch('/module_sizes.json', { cache: 'no-store', signal: request.signal })
            .then((reply) => reply.json())
            .then(setSizes)
            .catch(() => undefined);
        return () => request.abort();
    }, [change, isUpdating]);
    return sizes;
}

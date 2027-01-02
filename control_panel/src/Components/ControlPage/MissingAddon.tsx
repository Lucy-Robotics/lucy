/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Alert } from 'antd';
import { useIsPageOutdated } from '../../hooks/useIsPageOutdated.ts';

export function MissingAddon({ type }: { type: string }) {
    const where = useIsPageOutdated() ? 'page. Refresh the page to load it.' : 'panel build';
    return <Alert type="warning" showIcon title={`The addon that provides ${type} is missing from this ${where}`} />;
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { theme } from 'antd';

export const AXIS_ROW = 13;
const CENTRE = 118;
const REACH = 82;

export function AxisBar({ y, label, value, text }: { y: number; label: string; value: number; text: string }) {
    const { token } = theme.useToken();
    const shown = Math.max(-1, Math.min(1, value));
    return (
        <>
            <text x={8} y={y + 7} fontSize={8} fill={token.colorText}>{label}</text>
            <rect x={CENTRE - REACH} y={y} width={2 * REACH} height={8} rx={3} fill={token.colorFillSecondary} />
            <rect x={CENTRE + Math.min(0, shown) * REACH} y={y} width={Math.abs(shown) * REACH} height={8} fill={token.colorPrimary} />
            <text x={234} y={y + 7} fontSize={8} textAnchor="end" fill={token.colorText} style={{ fontVariantNumeric: 'tabular-nums' }}>{text}</text>
        </>
    );
}

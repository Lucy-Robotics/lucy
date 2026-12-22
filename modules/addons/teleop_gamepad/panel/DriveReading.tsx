/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Typography } from 'antd';

const { Text } = Typography;

export function DriveReading({ label, value }: { label: string; value: string }) {
    return (
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <Text type="secondary">{label}</Text>
            <Text>{value}</Text>
        </div>
    );
}

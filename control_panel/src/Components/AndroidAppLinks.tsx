/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Space } from 'antd';

const PRIVACY_URL = 'https://lucy-robotics.com/privacy/android';
const LICENSES_URL = '/licenses/';

export const AndroidAppLinks: React.FC = () => {
    if (!navigator.userAgent.includes('LucyAndroid')) return null;
    return (
        <Space size="large">
            <a href={PRIVACY_URL}>Privacy policy</a>
            <a href={LICENSES_URL}>Open source licenses</a>
        </Space>
    );
};

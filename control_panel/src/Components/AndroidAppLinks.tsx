/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';

const PRIVACY_URL = 'https://lucy-robotics.com/privacy/android';

export const AndroidAppLinks: React.FC = () => {
    if (!navigator.userAgent.includes('LucyAndroid')) return null;
    return <a href={PRIVACY_URL}>Privacy policy</a>;
};

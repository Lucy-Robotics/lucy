/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import Icon from '@ant-design/icons';
import type { GetProps } from 'antd';

const ExtensionsSvg = () => (
    <svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinejoin="round" aria-hidden="true">
        <rect x="3" y="11" width="7.5" height="7.5" />
        <rect x="3" y="3.5" width="7.5" height="7.5" />
        <rect x="10.5" y="11" width="7.5" height="7.5" />
        <rect x="14" y="3" width="7" height="7" transform="rotate(8 17.5 6.5)" />
    </svg>
);

export const ExtensionsIcon = (props: GetProps<typeof Icon>) => <Icon component={ExtensionsSvg} {...props} />;

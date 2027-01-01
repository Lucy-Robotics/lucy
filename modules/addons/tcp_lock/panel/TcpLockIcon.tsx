/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import Icon from '@ant-design/icons';
import type { GetProps } from 'antd';

const TcpLockSvg = () => (
    <svg
        viewBox="0 0 24 24"
        width="1em"
        height="1em"
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
    >
        <circle cx="12" cy="12" r="6" />
        <circle cx="12" cy="12" r="1" fill="currentColor" />
        <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
    </svg>
);

export const TcpLockOutlined = (props: Partial<GetProps<typeof Icon>>) => (
    <Icon component={TcpLockSvg} {...props} />
);

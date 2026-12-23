/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MouseEvent } from 'react';
import { Typography } from 'antd';
import { CheckOutlined, CopyOutlined } from '@ant-design/icons';

const { Paragraph } = Typography;
const COPY = [<span key="copy"><CopyOutlined /> Copy</span>, <span key="copied"><CheckOutlined /> Copied</span>];

const copyOnClick = (event: MouseEvent<HTMLElement>) =>
    event.currentTarget.querySelector<HTMLElement>('.ant-typography-copy')?.click();

export function CopyableCommand({ command }: { command: string }) {
    return (
        <Paragraph
            code
            copyable={{ text: command, icon: COPY, tooltips: false }}
            title="Click to copy"
            onClick={copyOnClick}
            style={{ whiteSpace: 'pre-wrap', marginBottom: 0, cursor: 'pointer' }}
        >
            {command}
        </Paragraph>
    );
}

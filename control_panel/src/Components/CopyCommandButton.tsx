/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type CSSProperties } from 'react';
import { Button } from 'antd';
import { CheckOutlined, CopyOutlined } from '@ant-design/icons';
import { copyText } from '../Utils/copyText.ts';

const COPIED_MS = 2000;

export function CopyCommandButton({ command, style }: { command: string; style?: CSSProperties }) {
    const [copied, setCopied] = useState(false);

    useEffect(() => {
        if (!copied) return;
        const timer = setTimeout(() => setCopied(false), COPIED_MS);
        return () => clearTimeout(timer);
    }, [copied]);

    return (
        <Button icon={copied ? <CheckOutlined /> : <CopyOutlined />} onClick={async () => setCopied(await copyText(command))} style={style}>
            {copied ? 'Copied' : `Copy "${command}"`}
        </Button>
    );
}

/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button } from 'antd';
import { CheckOutlined, CloseOutlined, CopyOutlined } from '@ant-design/icons';
import { useCopy, type CopyState } from '../hooks/useCopy';

const ICON = { idle: <CopyOutlined />, copied: <CheckOutlined />, failed: <CloseOutlined /> };
const WORD = { idle: 'Copy', copied: 'Copied', failed: 'Failed' };

export function CopyLabel({ state }: { state: CopyState }) {
    return <span className={`copy-label copy-${state}`}>{ICON[state]}<span>{WORD[state]}</span></span>;
}

/** `what` completes "Copy" for a screen reader. */
export function CopyButton({ text, what }: { text: string; what: string }) {
    const { state, copy } = useCopy();
    return (
        <>
            <Button size="small" aria-label={`${WORD[state]} ${what}`} onClick={() => copy(text)}>
                <CopyLabel state={state} />
            </Button>
            <span role="status" className="visually-hidden">{state !== 'idle' && WORD[state]}</span>
        </>
    );
}

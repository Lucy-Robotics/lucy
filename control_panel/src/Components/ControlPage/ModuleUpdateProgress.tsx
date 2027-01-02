/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { CaretRightOutlined, CheckOutlined, CloseOutlined, MinusOutlined } from '@ant-design/icons';
import { Typography } from 'antd';
import { UI_ACCENT_GREEN, UI_ERROR, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SECONDARY_MUTED } from '../../Constants/uiTheme.ts';
import type { UpdateStep } from '../../Services/lucyd/progress.ts';
import type { RunningChange } from '../../Services/lucyd/updateModules.ts';
import { ChamferBar } from '../ChamferBar.tsx';

const { Text } = Typography;
const ICONS = {
    wait: null,
    run: <CaretRightOutlined style={{ color: UI_ACCENT_GREEN }} />,
    ok: <CheckOutlined style={{ color: UI_ACCENT_GREEN }} />,
    fail: <CloseOutlined style={{ color: UI_ERROR }} />,
    cancel: <MinusOutlined style={{ color: UI_TEXT_SECONDARY_MUTED }} />,
};
const LINES = 4;
const LINE_HEIGHT = 18;
const LINES_STYLE = {
    height: LINES * LINE_HEIGHT, lineHeight: `${LINE_HEIGHT}px`, margin: 0, overflow: 'hidden', whiteSpace: 'pre', textOverflow: 'ellipsis',
    fontFamily: 'inherit', fontSize: 11, color: UI_TEXT_SECONDARY_MUTED,
} as const;
/** About what the usual steps take, so that the window does not shrink until they are known. */
const USUAL_HEIGHT = 366;

/** Its height never changes: the bar has its place before it is there. */
function Step({ number, step: { label, status, fraction, count } }: { number: number; step: UpdateStep }) {
    const isRunning = status === 'run';
    return (
        <li style={{ display: 'grid', gridTemplateColumns: '14px 16px minmax(0, 1fr) auto', columnGap: 6, gridTemplateRows: '20px 12px', fontSize: 13, lineHeight: '20px', color: isRunning || status === 'fail' ? UI_TEXT_PRIMARY_ON_DARK : UI_TEXT_SECONDARY_MUTED }}>
            <span>{ICONS[status]}</span>
            <span>{number}</span>
            <span title={label} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{label}</span>
            <span style={{ color: UI_TEXT_SECONDARY_MUTED }}>{count}</span>
            {isRunning && fraction !== null && <div style={{ gridColumn: '3 / -1' }}><ChamferBar fraction={fraction} label={label} isThin /></div>}
        </li>
    );
}

export function ModuleUpdateProgress({ change: { add, remove, progress }, label }: { change: RunningChange; label: (id: string) => string }) {
    const title = [...(add.length > 0 ? [`Adding ${add.map(label).join(', ')}`] : []), ...(remove.length > 0 ? [`Removing ${remove.map(label).join(', ')}`] : [])].join('. ');
    const steps = progress?.steps ?? [];
    const running = steps.filter(({ status }) => status === 'run');
    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, minHeight: steps.length > 0 ? undefined : USUAL_HEIGHT }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <Text strong role="status" style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>{title}</Text>
                <Text style={{ color: UI_TEXT_SECONDARY_MUTED, whiteSpace: 'nowrap' }}>{steps.length > 0 && `${steps.filter(({ status }) => status === 'ok').length}/${steps.length} steps`}</Text>
            </div>
            {steps.length > 0 && (
                <>
                    <ChamferBar fraction={steps.reduce((sum, { fraction }) => sum + (fraction ?? 0), 0) / steps.length} label={title} />
                    <ol style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                        {steps.map((step, index) => <Step key={index} number={index + 1} step={step} />)}
                    </ol>
                    <pre style={LINES_STYLE}>{running.flatMap(({ lines }) => lines.slice(-Math.floor(LINES / running.length))).join('\n')}</pre>
                </>
            )}
        </div>
    );
}

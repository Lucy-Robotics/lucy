/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { CheckOutlined, CloseOutlined, LoadingOutlined, MinusOutlined } from '@ant-design/icons';
import { Typography } from 'antd';
import { UI_ACCENT_GREEN, UI_ERROR, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SECONDARY_MUTED } from '../../Constants/uiTheme.ts';
import type { UpdateStep } from '../../Services/lucyd/progress.ts';
import type { RunningChange } from '../../Services/lucyd/updateModules.ts';
import { LoadingBar } from '../LoadingBar.tsx';

const { Text } = Typography;
const ICONS = {
    run: <LoadingOutlined style={{ color: UI_ACCENT_GREEN }} />,
    ok: <CheckOutlined style={{ color: UI_ACCENT_GREEN }} />,
    fail: <CloseOutlined style={{ color: UI_ERROR }} />,
    cancel: <MinusOutlined style={{ color: UI_TEXT_SECONDARY_MUTED }} />,
};
const LINE = 18;
/** As many as installer/progress.py keeps, so that the window does not move as they come. */
const LINES_STYLE = {
    height: 4 * LINE, lineHeight: `${LINE}px`, margin: '6px 0 0', overflow: 'hidden', whiteSpace: 'pre', textOverflow: 'ellipsis',
    fontSize: 11, color: UI_TEXT_SECONDARY_MUTED,
} as const;

function Step({ label, status, fraction, count, lines }: UpdateStep) {
    return (
        <div>
            <div style={{ display: 'flex', gap: 8, color: UI_TEXT_PRIMARY_ON_DARK }}>
                {ICONS[status]}
                <span style={{ flex: 1 }}>{label}</span>
                <span style={{ color: UI_TEXT_SECONDARY_MUTED }}>{count}</span>
            </div>
            {status === 'run' && (
                <>
                    <div role="progressbar" aria-label={label} aria-valuenow={fraction === null ? undefined : Math.round(fraction * 100)} style={{ marginTop: 6 }}>
                        <LoadingBar progress={fraction ?? 0} />
                    </div>
                    <pre style={LINES_STYLE}>{lines.join('\n')}</pre>
                </>
            )}
        </div>
    );
}

export function ModuleUpdateProgress({ change: { action, id, progress }, label }: { change: RunningChange; label: (id: string) => string }) {
    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <Text strong role="status" style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>{action === 'add' ? 'Adding' : 'Removing'} {label(id)}</Text>
                {progress && progress.total > 1 && <Text style={{ color: UI_TEXT_SECONDARY_MUTED }}>{progress.steps.filter(({ status }) => status === 'ok').length}/{progress.total} steps</Text>}
            </div>
            {progress?.steps.map((step, index) => <Step key={index} {...step} />)}
        </div>
    );
}
